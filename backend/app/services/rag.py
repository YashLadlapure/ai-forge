"""Project memory: indexing artifact versions and permission-filtered retrieval.

Retrieval applies tenant, project, artifact-visibility and version predicates inside the query, so
similarity ranking never sees a chunk the caller may not read. Indexing is shared per project;
access control happens at query time, using the same rules as the artifact screens.
"""

import hashlib
import logging
import math
import uuid

from sqlalchemy import delete, func, select, tuple_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.deps import AuthContext
from app.core.errors import AppError, forbidden, not_found
from app.models import (
    Artifact,
    ArtifactVersion,
    RagChunk,
    RagDocument,
    RagEvaluation,
)
from app.rag.chunking import chunk_text
from app.rag.embeddings import EmbeddingError, get_embedder
from app.schemas.common import Page
from app.schemas.rag import (
    EvalCaseOut,
    EvalIn,
    EvalOut,
    HitOut,
    MemoryStatus,
    SearchIn,
)
from app.services import artifacts

log = logging.getLogger("aiforge.rag")


def _wanted(
    s: Session, org_id: uuid.UUID, project_id: uuid.UUID
) -> dict[tuple[uuid.UUID, int], str]:
    """(artifact, version) -> content for every version that should be searchable."""
    arts = s.scalars(
        select(Artifact).where(
            Artifact.project_id == project_id,
            Artifact.organization_id == org_id,
            Artifact.deleted_at.is_(None),
            Artifact.status != "archived",
        )
    ).all()
    pairs = {(a.id, v) for a in arts for v in {a.current_version, a.approved_version} if v}
    if not pairs:
        return {}
    rows = s.execute(
        select(ArtifactVersion.artifact_id, ArtifactVersion.number, ArtifactVersion.content).where(
            tuple_(ArtifactVersion.artifact_id, ArtifactVersion.number).in_(pairs)
        )
    ).all()
    return {(r[0], r[1]): r[2] for r in rows}


def _hash(content: str) -> str:
    return hashlib.sha256(content.encode()).hexdigest()


def _stale(
    s: Session, org_id: uuid.UUID, project_id: uuid.UUID, identity: str
) -> tuple[dict[tuple[uuid.UUID, int], str], list[RagDocument], list[RagDocument]]:
    wanted = _wanted(s, org_id, project_id)
    docs = list(s.scalars(select(RagDocument).where(RagDocument.project_id == project_id)))
    current = {(d.artifact_id, d.version_number): d for d in docs}
    obsolete = [
        d
        for k, d in current.items()
        if k not in wanted or d.embed_model != identity or d.content_hash != _hash(wanted[k])
    ]
    fresh = [d for d in docs if d not in obsolete]
    return wanted, obsolete, fresh


def ensure_indexed(
    s: Session, org_id: uuid.UUID, project_id: uuid.UUID, force: bool = False
) -> int:
    """Bring the index in line with the artifacts. Returns the number of documents (re)indexed."""
    embedder = get_embedder()
    cfg = get_settings()
    wanted, obsolete, fresh = _stale(s, org_id, project_id, embedder.identity)
    if force:
        obsolete, fresh = obsolete + fresh, []
    for d in obsolete:
        s.execute(delete(RagChunk).where(RagChunk.document_id == d.id))
        s.delete(d)
    s.flush()
    have = {(d.artifact_id, d.version_number) for d in fresh}
    todo = [(k, text) for k, text in wanted.items() if k not in have]
    done = 0
    for (artifact_id, version), content in todo:
        chunks = chunk_text(content, cfg.rag_chunk_chars, cfg.rag_chunk_overlap)
        vectors = (
            embedder.embed([f"{c.heading}\n{c.text}" if c.heading else c.text for c in chunks])
            if chunks
            else []
        )
        doc = RagDocument(
            organization_id=org_id,
            project_id=project_id,
            artifact_id=artifact_id,
            version_number=version,
            content_hash=_hash(content),
            embed_model=embedder.identity,
            chunk_count=len(chunks),
        )
        s.add(doc)
        s.flush()
        s.add_all(
            RagChunk(
                organization_id=org_id,
                project_id=project_id,
                document_id=doc.id,
                artifact_id=artifact_id,
                version_number=version,
                position=c.position,
                heading=c.heading,
                text=c.text,
                embedding=v,
            )
            for c, v in zip(chunks, vectors, strict=True)
        )
        done += 1
    try:
        s.commit()
    except IntegrityError:  # a concurrent request indexed the same version first
        s.rollback()
    return done


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def search(
    ctx: AuthContext, project_id: uuid.UUID, query: str, k: int = 6, approved_only: bool = True
) -> list[HitOut]:
    s = ctx.session
    visible = artifacts.viewable_artifact_ids(ctx, project_id)  # also checks project membership
    if not visible:
        return []
    ensure_indexed(s, ctx.org_id, project_id)
    vec = get_embedder().embed([query])[0]
    version_col = Artifact.approved_version if approved_only else Artifact.current_version
    base = (
        select(RagChunk, Artifact)
        .join(Artifact, Artifact.id == RagChunk.artifact_id)
        .where(
            RagChunk.organization_id == ctx.org_id,
            RagChunk.project_id == project_id,
            RagChunk.artifact_id.in_(visible),
            RagChunk.version_number == version_col,
        )
    )
    scored: list[tuple[float, RagChunk, Artifact]] = []
    if s.get_bind().dialect.name == "postgresql":
        dist = RagChunk.embedding.cosine_distance(vec)
        for chunk, art, d in s.execute(base.add_columns(dist).order_by(dist).limit(k)).all():
            scored.append((1 - float(d), chunk, art))
    else:  # SQLite (tests): same filters, similarity computed here
        scored = sorted(
            ((_cosine(vec, c.embedding), c, a) for c, a in s.execute(base).all()),
            key=lambda t: -t[0],
        )[:k]
    return [
        HitOut(
            artifact_id=a.id,
            artifact_title=a.title,
            artifact_type=a.type,
            artifact_status=a.status,
            version=c.version_number,
            heading=c.heading,
            text=c.text,
            score=round(score, 4),
        )
        for score, c, a in scored
        if score > 0
    ]


def status(ctx: AuthContext, project_id: uuid.UUID) -> MemoryStatus:
    artifacts.viewable_artifact_ids(ctx, project_id)
    s = ctx.session
    embedder = get_embedder()
    wanted, obsolete, fresh = _stale(s, ctx.org_id, project_id, embedder.identity)
    chunks = (
        s.scalar(
            select(func.count()).select_from(RagChunk).where(RagChunk.project_id == project_id)
        )
        or 0
    )
    last = s.scalar(
        select(func.max(RagDocument.indexed_at)).where(RagDocument.project_id == project_id)
    )
    return MemoryStatus(
        embed_model=embedder.identity,
        indexed_documents=len(fresh),
        chunks=chunks,
        pending_documents=len(wanted) - len(fresh),
        last_indexed_at=last,
    )


def reindex(ctx: AuthContext, project_id: uuid.UUID) -> MemoryStatus:
    if not artifacts._access(ctx, project_id).is_pm:
        raise forbidden()
    try:
        ensure_indexed(ctx.session, ctx.org_id, project_id, force=True)
    except EmbeddingError as exc:
        raise AppError(502, "embedding_failed", str(exc)) from None
    return status(ctx, project_id)


def run_search(ctx: AuthContext, project_id: uuid.UUID, body: SearchIn) -> list[HitOut]:
    try:
        return search(ctx, project_id, body.query, body.k, body.approved_only)
    except EmbeddingError as exc:
        raise AppError(502, "embedding_failed", str(exc)) from None


def _out(e: RagEvaluation) -> EvalOut:
    return EvalOut(
        id=e.id,
        k=e.k,
        approved_only=e.approved_only,
        embed_model=e.embed_model,
        case_count=e.case_count,
        recall_at_k=e.recall_at_k,
        mrr=e.mrr,
        cases=[EvalCaseOut.model_validate(c) for c in e.cases],
        created_at=e.created_at,
    )


def evaluate(ctx: AuthContext, project_id: uuid.UUID, body: EvalIn) -> EvalOut:
    """Run labelled questions through retrieval as the caller and record recall@k and MRR."""
    visible = artifacts.viewable_artifact_ids(ctx, project_id)
    if not artifacts._access(ctx, project_id).is_pm:
        raise forbidden()
    for case in body.cases:
        if any(x not in visible for x in case.expected_artifact_ids):
            raise not_found("Artifact")
    results: list[EvalCaseOut] = []
    try:
        for case in body.cases:
            hits = search(ctx, project_id, case.question, body.k, body.approved_only)
            retrieved: list[str] = []
            for h in hits:  # one entry per artifact, in rank order
                if str(h.artifact_id) not in retrieved:
                    retrieved.append(str(h.artifact_id))
            expected = [str(x) for x in dict.fromkeys(case.expected_artifact_ids)]
            found = [x for x in expected if x in retrieved]
            first = min((retrieved.index(x) for x in found), default=None)
            results.append(
                EvalCaseOut(
                    question=case.question,
                    expected_artifact_ids=expected,
                    retrieved_artifact_ids=retrieved,
                    recall=len(found) / len(expected),
                    reciprocal_rank=0.0 if first is None else 1 / (first + 1),
                )
            )
    except EmbeddingError as exc:
        raise AppError(502, "embedding_failed", str(exc)) from None
    row = RagEvaluation(
        organization_id=ctx.org_id,
        project_id=project_id,
        requested_by=ctx.user.id,
        k=body.k,
        approved_only=body.approved_only,
        embed_model=get_embedder().identity,
        case_count=len(results),
        recall_at_k=sum(r.recall for r in results) / len(results),
        mrr=sum(r.reciprocal_rank for r in results) / len(results),
        cases=[r.model_dump() for r in results],
    )
    ctx.session.add(row)
    ctx.session.commit()
    return _out(row)


def list_evaluations(
    ctx: AuthContext, project_id: uuid.UUID, page: int, page_size: int
) -> Page[EvalOut]:
    artifacts.viewable_artifact_ids(ctx, project_id)
    s = ctx.session
    where = (RagEvaluation.project_id == project_id, RagEvaluation.organization_id == ctx.org_id)
    total = s.scalar(select(func.count()).select_from(RagEvaluation).where(*where)) or 0
    rows = s.scalars(
        select(RagEvaluation)
        .where(*where)
        .order_by(RagEvaluation.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return Page(items=[_out(r) for r in rows], page=page, page_size=page_size, total=total)
