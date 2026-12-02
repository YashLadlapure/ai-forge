"""Deployment records and delivery-health figures. People record deployments; nothing is deployed here."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select

from app.core.deps import AuthContext
from app.core.errors import bad_request
from app.core.permissions import Perm
from app.models import Deployment, User
from app.models.base import utcnow
from app.schemas.analytics import (
    DeploymentCreate,
    DeploymentOut,
    DeploymentSummary,
    EnvironmentState,
)
from app.schemas.common import Page
from app.services import projects as project_service
from app.services.governance import record_activity

ENVIRONMENTS = ("development", "staging", "production")


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def record(ctx: AuthContext, project_id: uuid.UUID, data: DeploymentCreate) -> DeploymentOut:
    project_service.load(ctx, project_id, Perm.DEPLOY_RECORD)
    when = _aware(data.deployed_at) if data.deployed_at else utcnow()
    if when > utcnow() + timedelta(minutes=5):
        raise bad_request("A deployment cannot be in the future", "invalid_date")
    row = Deployment(
        organization_id=ctx.org_id,
        project_id=project_id,
        environment=data.environment,
        version=data.version.strip(),
        status=data.status,
        git_ref=data.git_ref.strip(),
        notes=data.notes,
        deployed_at=when,
        created_by=ctx.user.id,
    )
    ctx.session.add(row)
    ctx.session.flush()
    record_activity(
        ctx.session,
        org_id=ctx.org_id,
        project_id=project_id,
        actor_id=ctx.user.id,
        verb="deployment.recorded",
        entity_type="deployment",
        entity_id=row.id,
        summary=f"{row.version} to {row.environment}: {row.status.replace('_', ' ')}",
    )
    ctx.session.commit()
    return _out(row, ctx.user.display_name)


def _out(d: Deployment, name: str | None) -> DeploymentOut:
    return DeploymentOut(
        id=d.id,
        environment=d.environment,
        version=d.version,
        status=d.status,
        git_ref=d.git_ref,
        notes=d.notes,
        deployed_at=d.deployed_at,
        created_by_name=name,
    )


def list_(
    ctx: AuthContext, project_id: uuid.UUID, environment: str | None, page: int, page_size: int
) -> Page[DeploymentOut]:
    project_service.load(ctx, project_id)
    conds = [Deployment.project_id == project_id, Deployment.organization_id == ctx.org_id]
    if environment:
        conds.append(Deployment.environment == environment)
    s = ctx.session
    total = s.scalar(select(func.count()).select_from(Deployment).where(*conds)) or 0
    rows = s.execute(
        select(Deployment, User.display_name)
        .outerjoin(User, User.id == Deployment.created_by)
        .where(*conds)
        .order_by(Deployment.deployed_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return Page(items=[_out(d, n) for d, n in rows], page=page, page_size=page_size, total=total)


def summarize(
    rows: list[Deployment], days: int, states: list[EnvironmentState] | None = None
) -> DeploymentSummary:
    """Frequency, change failure rate and mean time to restore over the given rows."""
    failed = [d for d in rows if d.status != "succeeded"]
    restores: list[float] = []
    for bad in failed:
        nxt = min(
            (
                d
                for d in rows
                if d.environment == bad.environment
                and d.project_id == bad.project_id
                and d.status == "succeeded"
                and _aware(d.deployed_at) > _aware(bad.deployed_at)
            ),
            key=lambda d: _aware(d.deployed_at),
            default=None,
        )
        if nxt is not None:
            restores.append((_aware(nxt.deployed_at) - _aware(bad.deployed_at)).total_seconds())
    return DeploymentSummary(
        days=days,
        total=len(rows),
        per_week=round(len(rows) / (days / 7), 2),
        failed=len(failed),
        change_failure_rate=round(len(failed) / len(rows), 3) if rows else None,
        mean_time_to_restore_hours=round(sum(restores) / len(restores) / 3600, 2)
        if restores
        else None,
        restores_measured=len(restores),
        environments=states or [],
    )


def window(
    ctx: AuthContext,
    days: int,
    project_ids: list[uuid.UUID],
    environment: str | None = None,
) -> list[Deployment]:
    since = utcnow() - timedelta(days=days)
    q = select(Deployment).where(
        Deployment.organization_id == ctx.org_id,
        Deployment.project_id.in_(project_ids),
        Deployment.deployed_at >= since,
    )
    if environment:
        q = q.where(Deployment.environment == environment)
    return list(ctx.session.scalars(q.order_by(Deployment.deployed_at)))


def states(ctx: AuthContext, project_id: uuid.UUID) -> list[EnvironmentState]:
    rows = list(
        ctx.session.scalars(
            select(Deployment)
            .where(Deployment.project_id == project_id, Deployment.organization_id == ctx.org_id)
            .order_by(Deployment.deployed_at.desc())
        )
    )
    out: list[EnvironmentState] = []
    for env in ENVIRONMENTS:
        mine = [d for d in rows if d.environment == env]
        last = mine[0] if mine else None
        good = next((d for d in mine if d.status == "succeeded"), None)
        out.append(
            EnvironmentState(
                environment=env,
                last_status=last.status if last else None,
                last_version=last.version if last else None,
                last_deployed_at=last.deployed_at if last else None,
                last_good_version=good.version if good else None,
                healthy=(last.status == "succeeded") if last else None,
            )
        )
    return out


def summary(
    ctx: AuthContext, project_id: uuid.UUID, days: int, environment: str | None
) -> DeploymentSummary:
    project_service.load(ctx, project_id)
    return summarize(window(ctx, days, [project_id], environment), days, states(ctx, project_id))
