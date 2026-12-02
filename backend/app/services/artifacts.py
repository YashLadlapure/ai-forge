"""Artifacts: lifecycle, immutable versions, diff, relationships, per-artifact permissions, approvals."""

import difflib
import uuid
from collections.abc import Sequence
from typing import Any, cast

from sqlalchemy import CursorResult, func, select
from sqlalchemy import update as sql_update

from app.core.deps import AuthContext
from app.core.errors import AppError, bad_request, conflict, forbidden, not_found
from app.core.permissions import PROJECT_ROLES, Perm, project_permissions
from app.models import (
    ApprovalRequest,
    Artifact,
    ArtifactPermission,
    ArtifactRelationship,
    ArtifactVersion,
    Project,
    ProjectMember,
    User,
    WorkflowStage,
)
from app.models.base import utcnow
from app.schemas.common import Page
from app.schemas.sdlc import (
    ApprovalOut,
    ArtifactCreate,
    ArtifactOut,
    ArtifactUpdate,
    DecisionIn,
    DiffOut,
    PermissionRule,
    RelationshipCreate,
    RelationshipOut,
    RevisionCreate,
    VersionOut,
)
from app.schemas.workspace import CommentCreate, CommentOut
from app.services import projects as project_service
from app.services import workitems
from app.services.governance import notify, record_activity, record_audit


class Access:
    """Who is asking, in which project. Built once per request by `_access`."""

    def __init__(self, ctx: AuthContext, project: Project, member: ProjectMember) -> None:
        self.ctx = ctx
        self.project = project
        self.roles = set(member.roles)
        self.perms = project_permissions(member.roles)

    @property
    def is_pm(self) -> bool:
        return Perm.ARTIFACT_APPROVE in self.perms


def _access(ctx: AuthContext, project_id: uuid.UUID) -> Access:
    project, member = project_service.load(ctx, project_id)
    return Access(ctx, project, member)


def _allowed(a: Access, art: Artifact, rules: Sequence[ArtifactPermission], action: str) -> bool:
    """Project role first, then per-artifact overrides. Deny wins. PMs and owners are never locked out."""
    base = Perm.PROJECT_VIEW if action == "view" else Perm.ARTIFACT_EDIT
    if base not in a.perms:
        return False
    if a.is_pm or art.owner_id == a.ctx.user.id:
        return True
    uid = str(a.ctx.user.id)
    scoped = [r for r in rules if r.action == action]
    mine = [
        r
        for r in scoped
        if (r.subject_type == "user" and r.subject == uid)
        or (r.subject_type == "role" and r.subject in a.roles)
    ]
    if any(r.effect == "deny" for r in mine):
        return False
    if any(r.effect == "allow" for r in scoped):  # an allow list restricts access to that list
        return any(r.effect == "allow" for r in mine)
    return True


def _rules(
    ctx: AuthContext, artifact_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, list[ArtifactPermission]]:
    out: dict[uuid.UUID, list[ArtifactPermission]] = {}
    if not artifact_ids:
        return out
    for r in ctx.session.scalars(
        select(ArtifactPermission).where(
            ArtifactPermission.artifact_id.in_(artifact_ids),
            ArtifactPermission.organization_id == ctx.org_id,
        )
    ):
        out.setdefault(r.artifact_id, []).append(r)
    return out


def _artifact(ctx: AuthContext, project_id: uuid.UUID, artifact_id: uuid.UUID) -> Artifact:
    art = ctx.session.scalar(
        select(Artifact).where(
            Artifact.id == artifact_id,
            Artifact.project_id == project_id,
            Artifact.organization_id == ctx.org_id,
            Artifact.deleted_at.is_(None),
        )
    )
    if art is None:
        raise not_found("Artifact")
    return art


def _visible(
    a: Access, project_id: uuid.UUID, artifact_id: uuid.UUID
) -> tuple[Artifact, list[ArtifactPermission]]:
    """Load an artifact the caller may view. Hidden artifacts look like missing ones (404)."""
    art = _artifact(a.ctx, project_id, artifact_id)
    rules = _rules(a.ctx, [art.id]).get(art.id, [])
    if not _allowed(a, art, rules, "view"):
        raise not_found("Artifact")
    return art, rules


def _editable(a: Access, project_id: uuid.UUID, artifact_id: uuid.UUID) -> Artifact:
    art, rules = _visible(a, project_id, artifact_id)
    if not _allowed(a, art, rules, "edit"):
        raise forbidden()
    return art


def viewable_artifact_ids(ctx: AuthContext, project_id: uuid.UUID) -> set[uuid.UUID]:
    """Ids of the active artifacts in a project that the caller may view (deny rules applied)."""
    a = _access(ctx, project_id)
    arts = ctx.session.scalars(
        select(Artifact).where(
            Artifact.project_id == project_id,
            Artifact.organization_id == ctx.org_id,
            Artifact.deleted_at.is_(None),
            Artifact.status != "archived",
        )
    ).all()
    rules = _rules(ctx, [x.id for x in arts])
    return {x.id for x in arts if _allowed(a, x, rules.get(x.id, []), "view")}


def _names(ctx: AuthContext, ids: set[uuid.UUID]) -> dict[uuid.UUID, str]:
    if not ids:
        return {}
    return {u.id: u.display_name for u in ctx.session.scalars(select(User).where(User.id.in_(ids)))}


def _out(
    a: Access,
    arts: Sequence[Artifact],
    rules: dict[uuid.UUID, list[ArtifactPermission]],
    content: dict[uuid.UUID, str] | None = None,
) -> list[ArtifactOut]:
    names = _names(a.ctx, {x.owner_id for x in arts})
    return [
        ArtifactOut(
            id=x.id,
            type=x.type,
            title=x.title,
            stage_key=x.stage_key,
            status=x.status,
            owner_id=x.owner_id,
            owner_name=names.get(x.owner_id, ""),
            current_version=x.current_version,
            approved_version=x.approved_version,
            row_version=x.row_version,
            updated_at=x.updated_at,
            created_at=x.created_at,
            can_edit=_allowed(a, x, rules.get(x.id, []), "edit"),
            content=content.get(x.id) if content else None,
        )
        for x in arts
    ]


def _stage_keys(ctx: AuthContext, project_id: uuid.UUID) -> set[str]:
    return set(
        ctx.session.scalars(select(WorkflowStage.key).where(WorkflowStage.project_id == project_id))
    )


def create(ctx: AuthContext, project_id: uuid.UUID, body: ArtifactCreate) -> ArtifactOut:
    a = _access(ctx, project_id)
    if Perm.ARTIFACT_EDIT not in a.perms:
        raise forbidden()
    if body.stage_key and body.stage_key not in _stage_keys(ctx, project_id):
        raise bad_request("Unknown workflow phase", "invalid_stage")
    s = ctx.session
    art = Artifact(
        organization_id=ctx.org_id,
        project_id=project_id,
        type=body.type,
        title=body.title.strip(),
        stage_key=body.stage_key,
        owner_id=ctx.user.id,
    )
    s.add(art)
    s.flush()
    s.add(
        ArtifactVersion(
            organization_id=ctx.org_id,
            artifact_id=art.id,
            number=1,
            content=body.content,
            change_note="Initial version",
            author_id=ctx.user.id,
        )
    )
    record_activity(
        s,
        org_id=ctx.org_id,
        project_id=project_id,
        actor_id=ctx.user.id,
        verb="artifact.created",
        entity_type="artifact",
        entity_id=art.id,
        summary=f"{ctx.user.display_name} created {body.type.replace('_', ' ')} '{art.title}'",
    )
    s.commit()
    return _out(a, [art], {}, {art.id: body.content})[0]


def list_artifacts(
    ctx: AuthContext,
    project_id: uuid.UUID,
    *,
    type_: str | None,
    status: str | None,
    stage_key: str | None,
    q: str | None,
    page: int,
    page_size: int,
) -> Page[ArtifactOut]:
    a = _access(ctx, project_id)
    stmt = select(Artifact).where(
        Artifact.project_id == project_id,
        Artifact.organization_id == ctx.org_id,
        Artifact.deleted_at.is_(None),
    )
    if type_:
        stmt = stmt.where(Artifact.type == type_)
    if status:
        stmt = stmt.where(Artifact.status == status)
    if stage_key:
        stmt = stmt.where(Artifact.stage_key == stage_key)
    if q:
        stmt = stmt.where(Artifact.title.ilike(f"%{q.strip()}%"))
    rows = list(ctx.session.scalars(stmt.order_by(Artifact.updated_at.desc())))
    rules = _rules(ctx, [r.id for r in rows])
    visible = [r for r in rows if _allowed(a, r, rules.get(r.id, []), "view")]
    start = (page - 1) * page_size
    chunk = visible[start : start + page_size]
    return Page(items=_out(a, chunk, rules), page=page, page_size=page_size, total=len(visible))


def get(ctx: AuthContext, project_id: uuid.UUID, artifact_id: uuid.UUID) -> ArtifactOut:
    a = _access(ctx, project_id)
    art, rules = _visible(a, project_id, artifact_id)
    content = _version(ctx, art, art.current_version).content
    return _out(a, [art], {art.id: rules}, {art.id: content})[0]


def update(
    ctx: AuthContext, project_id: uuid.UUID, artifact_id: uuid.UUID, body: ArtifactUpdate
) -> ArtifactOut:
    a = _access(ctx, project_id)
    art = _editable(a, project_id, artifact_id)
    values: dict[str, Any] = {}
    if body.title is not None:
        values["title"] = body.title.strip()
    if body.stage_key is not None:
        if body.stage_key and body.stage_key not in _stage_keys(ctx, project_id):
            raise bad_request("Unknown workflow phase", "invalid_stage")
        values["stage_key"] = body.stage_key or None
    result = cast(
        CursorResult[Any],
        ctx.session.execute(
            sql_update(Artifact)
            .where(Artifact.id == art.id, Artifact.row_version == body.row_version)
            .values(**values, row_version=Artifact.row_version + 1)
            .execution_options(synchronize_session=False)
        ),
    )
    if result.rowcount != 1:
        ctx.session.rollback()
        raise conflict(
            "This artifact was changed by someone else. Reload and try again.", "stale_version"
        )
    ctx.session.commit()
    ctx.session.refresh(art)
    return _out(a, [art], _rules(ctx, [art.id]))[0]


def archive(ctx: AuthContext, project_id: uuid.UUID, artifact_id: uuid.UUID) -> None:
    a = _access(ctx, project_id)
    art = _editable(a, project_id, artifact_id)
    if not a.is_pm and art.owner_id != ctx.user.id:
        raise forbidden()
    art.status = "archived"
    for req in ctx.session.scalars(
        select(ApprovalRequest).where(
            ApprovalRequest.artifact_id == art.id, ApprovalRequest.status == "pending"
        )
    ):
        req.status = "revision_requested"
        req.comments = "Artifact archived"
        req.decided_at = utcnow()
    record_activity(
        ctx.session,
        org_id=ctx.org_id,
        project_id=project_id,
        actor_id=ctx.user.id,
        verb="artifact.archived",
        entity_type="artifact",
        entity_id=art.id,
        summary=f"{ctx.user.display_name} archived '{art.title}'",
    )
    ctx.session.commit()


# ---- versions ----------------------------------------------------------------------------


def _version(ctx: AuthContext, art: Artifact, number: int) -> ArtifactVersion:
    v = ctx.session.scalar(
        select(ArtifactVersion).where(
            ArtifactVersion.artifact_id == art.id,
            ArtifactVersion.organization_id == ctx.org_id,
            ArtifactVersion.number == number,
        )
    )
    if v is None:
        raise not_found("Version")
    return v


def revise(
    ctx: AuthContext, project_id: uuid.UUID, artifact_id: uuid.UUID, body: RevisionCreate
) -> ArtifactOut:
    a = _access(ctx, project_id)
    art = _editable(a, project_id, artifact_id)
    s = ctx.session
    if art.status == "in_review":
        raise conflict(
            "This artifact is in review. Ask for revisions or a decision first.", "in_review"
        )
    if art.status == "archived":
        raise conflict("Archived artifacts cannot be edited", "archived")
    # Compare-and-swap on the version this edit was based on: a concurrent save makes this fail.
    result = cast(
        CursorResult[Any],
        s.execute(
            sql_update(Artifact)
            .where(Artifact.id == art.id, Artifact.current_version == body.base_version)
            .values(
                current_version=body.base_version + 1,
                status="draft",
                row_version=Artifact.row_version + 1,
                updated_at=utcnow(),
            )
            .execution_options(synchronize_session=False)
        ),
    )
    if result.rowcount != 1:
        s.rollback()
        raise conflict(
            "Someone else saved a newer version. Open the latest version and re-apply your changes.",
            "stale_version",
        )
    s.add(
        ArtifactVersion(
            organization_id=ctx.org_id,
            artifact_id=art.id,
            number=body.base_version + 1,
            content=body.content,
            change_note=body.change_note.strip() or f"Version {body.base_version + 1}",
            author_id=ctx.user.id,
        )
    )
    record_activity(
        s,
        org_id=ctx.org_id,
        project_id=project_id,
        actor_id=ctx.user.id,
        verb="artifact.revised",
        entity_type="artifact",
        entity_id=art.id,
        summary=f"{ctx.user.display_name} saved version {body.base_version + 1} of '{art.title}'",
    )
    s.commit()
    s.refresh(art)
    return _out(a, [art], _rules(ctx, [art.id]), {art.id: body.content})[0]


def list_versions(
    ctx: AuthContext, project_id: uuid.UUID, artifact_id: uuid.UUID
) -> list[VersionOut]:
    a = _access(ctx, project_id)
    art, _ = _visible(a, project_id, artifact_id)
    rows = ctx.session.scalars(
        select(ArtifactVersion)
        .where(ArtifactVersion.artifact_id == art.id)
        .order_by(ArtifactVersion.number.desc())
    ).all()
    names = _names(ctx, {v.author_id for v in rows})
    return [
        VersionOut(
            number=v.number,
            change_note=v.change_note,
            author_name=names.get(v.author_id, ""),
            created_at=v.created_at,
        )
        for v in rows
    ]


def get_version(
    ctx: AuthContext, project_id: uuid.UUID, artifact_id: uuid.UUID, number: int
) -> VersionOut:
    a = _access(ctx, project_id)
    art, _ = _visible(a, project_id, artifact_id)
    v = _version(ctx, art, number)
    name = _names(ctx, {v.author_id}).get(v.author_id, "")
    return VersionOut(
        number=v.number,
        change_note=v.change_note,
        author_name=name,
        created_at=v.created_at,
        content=v.content,
    )


def diff(
    ctx: AuthContext, project_id: uuid.UUID, artifact_id: uuid.UUID, from_n: int, to_n: int
) -> DiffOut:
    a = _access(ctx, project_id)
    art, _ = _visible(a, project_id, artifact_id)
    old, new = _version(ctx, art, from_n), _version(ctx, art, to_n)
    lines = list(
        difflib.unified_diff(
            old.content.splitlines(),
            new.content.splitlines(),
            fromfile=f"v{from_n}",
            tofile=f"v{to_n}",
            lineterm="",
        )
    )
    added = sum(1 for x in lines if x.startswith("+") and not x.startswith("+++"))
    removed = sum(1 for x in lines if x.startswith("-") and not x.startswith("---"))
    return DiffOut(
        from_version=from_n, to_version=to_n, diff="\n".join(lines), added=added, removed=removed
    )


# ---- relationships -----------------------------------------------------------------------


def add_relationship(
    ctx: AuthContext, project_id: uuid.UUID, artifact_id: uuid.UUID, body: RelationshipCreate
) -> RelationshipOut:
    a = _access(ctx, project_id)
    src = _editable(a, project_id, artifact_id)
    dst, _ = _visible(a, project_id, body.to_id)
    if src.id == dst.id:
        raise bad_request("An artifact cannot relate to itself", "invalid_link")
    if ctx.session.scalar(
        select(ArtifactRelationship.id).where(
            ArtifactRelationship.from_id == src.id,
            ArtifactRelationship.to_id == dst.id,
            ArtifactRelationship.kind == body.kind,
        )
    ):
        raise conflict("These artifacts are already related", "duplicate_link")
    rel = ArtifactRelationship(
        organization_id=ctx.org_id,
        project_id=project_id,
        from_id=src.id,
        to_id=dst.id,
        kind=body.kind,
    )
    ctx.session.add(rel)
    ctx.session.commit()
    return RelationshipOut(
        id=rel.id,
        kind=rel.kind,
        direction="outgoing",
        other_id=dst.id,
        other_title=dst.title,
        other_type=dst.type,
        other_status=dst.status,
    )


def list_relationships(
    ctx: AuthContext, project_id: uuid.UUID, artifact_id: uuid.UUID
) -> list[RelationshipOut]:
    a = _access(ctx, project_id)
    art, _ = _visible(a, project_id, artifact_id)
    rels = ctx.session.scalars(
        select(ArtifactRelationship).where(
            ArtifactRelationship.project_id == project_id,
            (ArtifactRelationship.from_id == art.id) | (ArtifactRelationship.to_id == art.id),
        )
    ).all()
    others = {
        x.id: x
        for x in ctx.session.scalars(
            select(Artifact).where(
                Artifact.id.in_({i for r in rels for i in (r.from_id, r.to_id)} - {art.id}),
                Artifact.deleted_at.is_(None),
            )
        )
    }
    rules = _rules(ctx, list(others))
    out = []
    for r in rels:
        outgoing = r.from_id == art.id
        other = others.get(r.to_id if outgoing else r.from_id)
        if other is None or not _allowed(a, other, rules.get(other.id, []), "view"):
            continue  # never reveal artifacts the caller cannot open
        out.append(
            RelationshipOut(
                id=r.id,
                kind=r.kind,
                direction="outgoing" if outgoing else "incoming",
                other_id=other.id,
                other_title=other.title,
                other_type=other.type,
                other_status=other.status,
            )
        )
    return out


def remove_relationship(
    ctx: AuthContext, project_id: uuid.UUID, artifact_id: uuid.UUID, relationship_id: uuid.UUID
) -> None:
    a = _access(ctx, project_id)
    art = _editable(a, project_id, artifact_id)
    rel = ctx.session.scalar(
        select(ArtifactRelationship).where(
            ArtifactRelationship.id == relationship_id,
            ArtifactRelationship.project_id == project_id,
            (ArtifactRelationship.from_id == art.id) | (ArtifactRelationship.to_id == art.id),
        )
    )
    if rel is None:
        raise not_found("Relationship")
    ctx.session.delete(rel)
    ctx.session.commit()


# ---- per-artifact permissions ------------------------------------------------------------


def get_permissions(
    ctx: AuthContext, project_id: uuid.UUID, artifact_id: uuid.UUID
) -> list[PermissionRule]:
    a = _access(ctx, project_id)
    art, rules = _visible(a, project_id, artifact_id)
    if not a.is_pm and art.owner_id != ctx.user.id:
        raise forbidden()
    return [
        PermissionRule.model_validate(
            {
                "subject_type": r.subject_type,
                "subject": r.subject,
                "action": r.action,
                "effect": r.effect,
            }
        )
        for r in rules
    ]


def set_permissions(
    ctx: AuthContext, project_id: uuid.UUID, artifact_id: uuid.UUID, rules: list[PermissionRule]
) -> list[PermissionRule]:
    a = _access(ctx, project_id)
    art, old = _visible(a, project_id, artifact_id)
    if not a.is_pm and art.owner_id != ctx.user.id:
        raise forbidden()
    s = ctx.session
    member_ids = {
        str(uid)
        for uid in s.scalars(
            select(ProjectMember.user_id).where(
                ProjectMember.project_id == project_id, ProjectMember.organization_id == ctx.org_id
            )
        )
    }
    seen: set[tuple[str, str, str]] = set()
    for r in rules:
        if r.subject_type == "role" and r.subject not in PROJECT_ROLES:
            raise AppError(422, "invalid_role", f"Unknown project role: {r.subject}")
        if r.subject_type == "user" and r.subject not in member_ids:
            raise bad_request("Users must be members of this project", "not_project_member")
        key = (r.subject_type, r.subject, r.action)
        if key in seen:
            raise bad_request("Duplicate rule for the same subject and action", "duplicate_rule")
        seen.add(key)
    before = [
        {"type": r.subject_type, "subject": r.subject, "action": r.action, "effect": r.effect}
        for r in old
    ]
    for stale in old:
        s.delete(stale)
    s.flush()
    for r in rules:
        s.add(
            ArtifactPermission(
                organization_id=ctx.org_id,
                artifact_id=art.id,
                subject_type=r.subject_type,
                subject=r.subject,
                action=r.action,
                effect=r.effect,
            )
        )
    record_audit(
        s,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action="artifact.permissions_changed",
        entity_type="artifact",
        entity_id=art.id,
        before={"rules": before},
        after={"rules": [r.model_dump() for r in rules]},
    )
    s.commit()
    return rules


# ---- comments ----------------------------------------------------------------------------


def list_comments(
    ctx: AuthContext, project_id: uuid.UUID, artifact_id: uuid.UUID
) -> list[CommentOut]:
    a = _access(ctx, project_id)
    art, _ = _visible(a, project_id, artifact_id)
    return workitems.list_comments(ctx, project_id, "artifact", art.id)


def add_comment(
    ctx: AuthContext, project_id: uuid.UUID, artifact_id: uuid.UUID, body: CommentCreate
) -> CommentOut:
    a = _access(ctx, project_id)
    art, _ = _visible(a, project_id, artifact_id)
    return workitems.add_comment(
        ctx,
        project_id,
        "artifact",
        art.id,
        body,
        label=f"'{art.title}'",
        notify_users=[art.owner_id],
    )


# ---- approvals ---------------------------------------------------------------------------


def submit(ctx: AuthContext, project_id: uuid.UUID, artifact_id: uuid.UUID) -> ArtifactOut:
    a = _access(ctx, project_id)
    art = _editable(a, project_id, artifact_id)
    s = ctx.session
    if art.status not in ("draft", "rejected"):
        raise conflict("Only a draft or rejected artifact can be submitted", "invalid_state")
    s.add(
        ApprovalRequest(
            organization_id=ctx.org_id,
            project_id=project_id,
            artifact_id=art.id,
            version_number=art.current_version,
            requested_by=ctx.user.id,
        )
    )
    art.status = "in_review"
    art.row_version += 1
    approvers = s.scalars(
        select(ProjectMember).where(
            ProjectMember.project_id == project_id, ProjectMember.organization_id == ctx.org_id
        )
    ).all()
    for m in approvers:
        if m.user_id != ctx.user.id and Perm.ARTIFACT_APPROVE in project_permissions(m.roles):
            notify(
                s,
                org_id=ctx.org_id,
                user_id=m.user_id,
                type_="approval.requested",
                title=f"Approval needed: {art.title}",
                body=f"{ctx.user.display_name} submitted version {art.current_version} for review",
                entity_type="artifact",
                entity_id=art.id,
            )
    record_activity(
        s,
        org_id=ctx.org_id,
        project_id=project_id,
        actor_id=ctx.user.id,
        verb="artifact.submitted",
        entity_type="artifact",
        entity_id=art.id,
        summary=f"{ctx.user.display_name} submitted '{art.title}' (v{art.current_version}) for approval",
    )
    s.commit()
    return _out(a, [art], _rules(ctx, [art.id]))[0]


def _approval_outs(
    ctx: AuthContext, rows: Sequence[tuple[ApprovalRequest, Artifact, Project]]
) -> list[ApprovalOut]:
    names = _names(ctx, {u for r, _, _ in rows for u in (r.requested_by, r.decided_by) if u})
    return [
        ApprovalOut(
            id=r.id,
            project_id=r.project_id,
            project_key=p.key,
            artifact_id=art.id,
            artifact_title=art.title,
            artifact_type=art.type,
            version_number=r.version_number,
            status=r.status,
            requested_by_name=names.get(r.requested_by, ""),
            decided_by_name=names.get(r.decided_by) if r.decided_by else None,
            decided_at=r.decided_at,
            comments=r.comments,
            created_at=r.created_at,
            is_current=r.version_number == art.current_version,
        )
        for r, art, p in rows
    ]


def list_approvals(
    ctx: AuthContext, status: str | None, project_id: uuid.UUID | None, page: int, page_size: int
) -> Page[ApprovalOut]:
    """Approvals in projects the caller belongs to, limited to artifacts they may view."""
    s = ctx.session
    members = {
        m.project_id: m
        for m in s.scalars(
            select(ProjectMember).where(
                ProjectMember.user_id == ctx.user.id, ProjectMember.organization_id == ctx.org_id
            )
        )
    }
    if project_id:
        members = {k: v for k, v in members.items() if k == project_id}
    if not members:
        return Page(items=[], page=page, page_size=page_size, total=0)
    stmt = (
        select(ApprovalRequest, Artifact, Project)
        .join(Artifact, Artifact.id == ApprovalRequest.artifact_id)
        .join(Project, Project.id == ApprovalRequest.project_id)
        .where(
            ApprovalRequest.project_id.in_(list(members)),
            ApprovalRequest.organization_id == ctx.org_id,
            Project.deleted_at.is_(None),
        )
        .order_by(ApprovalRequest.created_at.desc())
    )
    if status:
        stmt = stmt.where(ApprovalRequest.status == status)
    rows = [(r, art, p) for r, art, p in s.execute(stmt).all()]
    rules = _rules(ctx, [art.id for _, art, _ in rows])
    visible = []
    for r, art, p in rows:
        acc = Access(ctx, p, members[p.id])
        if _allowed(acc, art, rules.get(art.id, []), "view"):
            visible.append((r, art, p))
    start = (page - 1) * page_size
    return Page(
        items=_approval_outs(ctx, visible[start : start + page_size]),
        page=page,
        page_size=page_size,
        total=len(visible),
    )


def _request(ctx: AuthContext, approval_id: uuid.UUID) -> tuple[ApprovalRequest, Artifact, Access]:
    req = ctx.session.scalar(
        select(ApprovalRequest).where(
            ApprovalRequest.id == approval_id, ApprovalRequest.organization_id == ctx.org_id
        )
    )
    if req is None:
        raise not_found("Approval")
    a = _access(ctx, req.project_id)  # 404 if the caller is not in the project
    art, _ = _visible(a, req.project_id, req.artifact_id)
    return req, art, a


def get_approval(ctx: AuthContext, approval_id: uuid.UUID) -> ApprovalOut:
    req, art, a = _request(ctx, approval_id)
    return _approval_outs(ctx, [(req, art, a.project)])[0]


def decide(
    ctx: AuthContext, approval_id: uuid.UUID, decision: str, body: DecisionIn
) -> ApprovalOut:
    req, art, a = _request(ctx, approval_id)
    s = ctx.session
    if Perm.ARTIFACT_APPROVE not in a.perms:
        raise forbidden()
    if req.status != "pending":
        raise conflict("This request has already been decided", "already_decided")
    if req.version_number != art.current_version:
        raise conflict("A newer version exists. This request is out of date.", "stale_version")
    if decision != "approve" and not body.comments.strip():
        raise AppError(422, "comments_required", "Explain why in the comments")
    if req.requested_by == ctx.user.id:
        others = s.scalars(
            select(ProjectMember).where(
                ProjectMember.project_id == req.project_id,
                ProjectMember.user_id != ctx.user.id,
                ProjectMember.organization_id == ctx.org_id,
            )
        ).all()
        if any(Perm.ARTIFACT_APPROVE in project_permissions(m.roles) for m in others):
            raise forbidden("A different project manager must decide on your own submission")
    status = {
        "approve": "approved",
        "reject": "rejected",
        "request_revision": "revision_requested",
    }[decision]
    req.status = status
    req.decided_by = ctx.user.id
    req.decided_at = utcnow()
    req.comments = body.comments.strip()
    art.row_version += 1
    if decision == "approve":
        art.status = "approved"
        art.approved_version = req.version_number
    elif decision == "reject":
        art.status = "rejected"
    else:
        art.status = "draft"
    verb = {
        "approve": "approved",
        "reject": "rejected",
        "request_revision": "asked for changes to",
    }[decision]
    record_activity(
        s,
        org_id=ctx.org_id,
        project_id=req.project_id,
        actor_id=ctx.user.id,
        verb=f"artifact.{status}",
        entity_type="artifact",
        entity_id=art.id,
        summary=f"{ctx.user.display_name} {verb} '{art.title}' (v{req.version_number})",
    )
    for uid in {req.requested_by, art.owner_id} - {ctx.user.id}:
        notify(
            s,
            org_id=ctx.org_id,
            user_id=uid,
            type_=f"approval.{status}",
            title=f"'{art.title}' was {status.replace('_', ' ')}",
            body=req.comments,
            entity_type="artifact",
            entity_id=art.id,
        )
    record_audit(
        s,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action=f"approval.{status}",
        entity_type="artifact",
        entity_id=art.id,
        after={"version": req.version_number},
    )
    s.commit()
    return _approval_outs(ctx, [(req, art, a.project)])[0]


def count_pending(ctx: AuthContext, project_id: uuid.UUID) -> int:
    return int(
        ctx.session.scalar(
            select(func.count())
            .select_from(ApprovalRequest)
            .where(
                ApprovalRequest.project_id == project_id,
                ApprovalRequest.organization_id == ctx.org_id,
                ApprovalRequest.status == "pending",
            )
        )
        or 0
    )
