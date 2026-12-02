"""Security findings: secret scans over what the caller can read, dependency scans via OSV."""

import hashlib
import uuid

from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.deps import AuthContext
from app.core.errors import bad_request, not_found
from app.core.permissions import Perm
from app.models import Artifact, ArtifactVersion, SecurityFinding, WorkItem
from app.scanning import deps as dep_scan
from app.scanning import secrets as secret_scan
from app.schemas.common import Page
from app.schemas.quality import (
    DependencyScanIn,
    FindingOut,
    FindingUpdate,
    ScanResult,
)
from app.services import artifacts
from app.services import projects as project_service
from app.services.governance import record_activity

SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}


def _out(f: SecurityFinding) -> FindingOut:
    return FindingOut(
        id=f.id,
        source=f.source,
        severity=f.severity,
        title=f.title,
        location=f.location,
        detail=f.detail,
        status=f.status,
        status_note=f.status_note,
        created_at=f.created_at,
        updated_at=f.updated_at,
    )


def _record(
    ctx: AuthContext, project_id: uuid.UUID, rows: list[tuple[str, str, str, str, str, str]]
) -> tuple[int, int, int]:
    """rows: (source, severity, title, location, detail, fingerprint). Returns (new, reopened, existing)."""
    s = ctx.session
    existing = {
        f.fingerprint: f
        for f in s.scalars(select(SecurityFinding).where(SecurityFinding.project_id == project_id))
    }
    new = reopened = same = 0
    for source, severity, title, location, detail, fp in rows:
        f = existing.get(fp)
        if f is None:
            s.add(
                SecurityFinding(
                    organization_id=ctx.org_id,
                    project_id=project_id,
                    source=source,
                    severity=severity,
                    title=title[:300],
                    location=location[:300],
                    detail=detail,
                    fingerprint=fp,
                    created_by=ctx.user.id,
                )
            )
            existing[fp] = f = SecurityFinding(fingerprint=fp)  # guards duplicates within one scan
            new += 1
        elif f.status == "fixed":
            f.status, f.status_note = "open", "Found again by a later scan."
            reopened += 1
        else:
            same += 1
    return new, reopened, same


def scan_secrets(ctx: AuthContext, project_id: uuid.UUID) -> ScanResult:
    project, _ = project_service.load(ctx, project_id, Perm.SECURITY_MANAGE)
    s = ctx.session
    viewable = artifacts.viewable_artifact_ids(ctx, project_id)  # a scan never reads hidden text
    rows: list[tuple[str, str, str, str, str, str]] = []
    scanned = 0
    if viewable:
        for art, ver in s.execute(
            select(Artifact, ArtifactVersion)
            .join(
                ArtifactVersion,
                (ArtifactVersion.artifact_id == Artifact.id)
                & (ArtifactVersion.number == Artifact.current_version),
            )
            .where(Artifact.id.in_(viewable))
        ):
            scanned += 1
            for h in secret_scan.scan_text(ver.content):
                loc = f"Artifact “{art.title}” line {h.line}"
                rows.append(
                    (
                        "secret_scan",
                        h.severity,
                        h.title,
                        loc,
                        f"Looks like {h.title.lower()} ({h.preview}). Remove it and rotate it.",
                        hashlib.sha256(f"{art.id}|{h.rule}|{h.digest}".encode()).hexdigest()[:32],
                    )
                )
    for item in s.scalars(
        select(WorkItem).where(
            WorkItem.project_id == project_id,
            WorkItem.organization_id == ctx.org_id,
            WorkItem.deleted_at.is_(None),
        )
    ):
        text = f"{item.description}\n{item.acceptance_criteria}"
        if not text.strip():
            continue
        scanned += 1
        for h in secret_scan.scan_text(text):
            loc = f"{project.key}-{item.number} line {h.line}"
            rows.append(
                (
                    "secret_scan",
                    h.severity,
                    h.title,
                    loc,
                    f"Looks like {h.title.lower()} ({h.preview}). Remove it and rotate it.",
                    hashlib.sha256(f"{item.id}|{h.rule}|{h.digest}".encode()).hexdigest()[:32],
                )
            )
    new, reopened, same = _record(ctx, project_id, rows)
    record_activity(
        s,
        org_id=ctx.org_id,
        project_id=project_id,
        actor_id=ctx.user.id,
        verb="scan.secrets",
        entity_type="project",
        entity_id=project_id,
        summary=f"{ctx.user.display_name} ran a secret scan: {new} new finding(s)",
    )
    s.commit()
    return ScanResult(
        scanned=scanned,
        new=new,
        reopened=reopened,
        existing=same,
        note="Pattern-based: it finds well-known credential shapes, not every secret.",
    )


def scan_dependencies(
    ctx: AuthContext, project_id: uuid.UUID, body: DependencyScanIn
) -> ScanResult:
    project_service.load(ctx, project_id, Perm.SECURITY_MANAGE)
    try:
        deps, skipped = dep_scan.parse_manifest(body.filename, body.content)
    except dep_scan.ManifestError as exc:
        raise bad_request(str(exc), "invalid_manifest") from None
    if not deps:
        raise bad_request("No pinned dependencies were found in that file", "no_dependencies")
    try:
        advisories = dep_scan.lookup(deps, get_settings().osv_api_url)
    except dep_scan.ScanUnavailable as exc:
        raise bad_request(str(exc), "scan_unavailable") from None
    name = body.filename.rsplit("/", 1)[-1]
    rows = [
        (
            "dependency_scan",
            a.severity,
            f"{a.dep.name} {a.dep.version}: {a.id}",
            f"{name} ({a.dep.ecosystem})",
            a.summary or "See the advisory for details.",
            hashlib.sha256(
                f"{a.dep.ecosystem}|{a.dep.name}|{a.dep.version}|{a.id}".encode()
            ).hexdigest()[:32],
        )
        for a in advisories
    ]
    new, reopened, same = _record(ctx, project_id, rows)
    record_activity(
        ctx.session,
        org_id=ctx.org_id,
        project_id=project_id,
        actor_id=ctx.user.id,
        verb="scan.dependencies",
        entity_type="project",
        entity_id=project_id,
        summary=f"{ctx.user.display_name} scanned {name}: {new} new advisory finding(s)",
    )
    ctx.session.commit()
    approx = any(d.approximate for d in deps)
    return ScanResult(
        scanned=len(deps),
        new=new,
        reopened=reopened,
        existing=same,
        skipped=skipped,
        note="Package names and versions were sent to osv.dev."
        + (" Some versions were ranges and were checked at their base version." if approx else ""),
    )


def list_findings(
    ctx: AuthContext,
    project_id: uuid.UUID,
    status: str | None,
    severity: str | None,
    page: int,
    page_size: int,
) -> Page[FindingOut]:
    project_service.load(ctx, project_id, Perm.SECURITY_MANAGE)
    conds = [
        SecurityFinding.project_id == project_id,
        SecurityFinding.organization_id == ctx.org_id,
    ]
    if status:
        conds.append(SecurityFinding.status == status)
    if severity:
        conds.append(SecurityFinding.severity == severity)
    s = ctx.session
    total = s.scalar(select(func.count()).select_from(SecurityFinding).where(*conds)) or 0
    rows = s.scalars(select(SecurityFinding).where(*conds)).all()
    rows = sorted(rows, key=lambda f: (SEVERITY_ORDER.get(f.severity, 9), f.created_at))
    start = (page - 1) * page_size
    return Page(
        items=[_out(f) for f in rows[start : start + page_size]],
        page=page,
        page_size=page_size,
        total=total,
    )


def update_finding(
    ctx: AuthContext, project_id: uuid.UUID, finding_id: uuid.UUID, body: FindingUpdate
) -> FindingOut:
    project_service.load(ctx, project_id, Perm.SECURITY_MANAGE)
    f = ctx.session.scalar(
        select(SecurityFinding).where(
            SecurityFinding.id == finding_id,
            SecurityFinding.project_id == project_id,
            SecurityFinding.organization_id == ctx.org_id,
        )
    )
    if f is None:
        raise not_found("Finding")
    if body.status in ("accepted_risk", "false_positive") and not body.note.strip():
        raise bad_request("Say why in the note", "note_required")
    f.status, f.status_note = body.status, body.note.strip()
    record_activity(
        ctx.session,
        org_id=ctx.org_id,
        project_id=project_id,
        actor_id=ctx.user.id,
        verb="finding.status",
        entity_type="security_finding",
        entity_id=f.id,
        summary=f"{ctx.user.display_name} marked a finding {body.status.replace('_', ' ')}",
    )
    ctx.session.commit()
    return _out(f)
