"""Organization dashboard, activity, notifications and audit-log reads (all tenant scoped)."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select

from app.core.deps import AuthContext
from app.core.errors import not_found
from app.models import ActivityLog, AuditLog, Notification, Project, User
from app.repositories import projects as repo
from app.schemas.common import Page
from app.schemas.dashboard import (
    ActivityOut,
    AuditOut,
    Counts,
    DashboardOut,
    NotificationOut,
    ProjectRow,
    UnavailableWidget,
)
from app.services import projects as project_service

UNAVAILABLE = [
    ("team_capacity_and_workload", "Needs tasks and assignments (Phase 3)"),
    ("milestones_and_timelines", "Needs milestones and sprints (Phase 3)"),
    ("pending_approvals", "Needs the approval engine (Phase 3/4)"),
    ("ai_agent_activity", "Needs AI agents (Phase 4)"),
    ("quality_and_test_coverage", "Needs testing data (Phase 6/7)"),
    ("engineering_intelligence", "Needs ML models and metrics (Phase 6)"),
]


def dashboard(ctx: AuthContext) -> DashboardOut:
    s = ctx.session
    rows = s.execute(
        repo.visible_projects(ctx.org_id, ctx.user.id).order_by(Project.updated_at.desc())
    ).all()
    projects = [p for p, _ in rows]
    open_ = [p for p in projects if p.status != "archived"]
    counts = Counts(
        total=len(open_),
        active=sum(p.status == "active" for p in open_),
        completed=sum(p.status == "completed" for p in open_),
        delayed=sum(project_service.is_delayed(p) for p in open_),
        at_risk=sum(
            p.health in ("at_risk", "off_track") and p.status in ("planning", "active")
            for p in open_
        ),
    )
    project_ids = [p.id for p in open_]
    activity: list[ActivityOut] = []
    if project_ids:
        act_rows = s.execute(
            select(ActivityLog, User.display_name)
            .outerjoin(User, User.id == ActivityLog.actor_id)
            .where(
                ActivityLog.organization_id == ctx.org_id, ActivityLog.project_id.in_(project_ids)
            )
            .order_by(ActivityLog.created_at.desc())
            .limit(10)
        ).all()
        activity = [
            ActivityOut(
                id=a.id,
                project_id=a.project_id,
                actor_name=name,
                verb=a.verb,
                summary=a.summary,
                created_at=a.created_at,
            )
            for a, name in act_rows
        ]
    unread = (
        s.scalar(
            select(func.count())
            .select_from(Notification)
            .where(
                Notification.user_id == ctx.user.id,
                Notification.organization_id == ctx.org_id,
                Notification.read_at.is_(None),
            )
        )
        or 0
    )
    return DashboardOut(
        counts=counts,
        projects=[
            ProjectRow(
                id=p.id,
                key=p.key,
                name=p.name,
                status=p.status,
                health=p.health,
                methodology=p.methodology,
                target_date=p.target_date,
                is_delayed=project_service.is_delayed(p),
            )
            for p in open_[:50]
        ],
        recent_activity=activity,
        unread_notifications=unread,
        unavailable=[UnavailableWidget(widget=w, reason=r) for w, r in UNAVAILABLE],
    )


def project_activity(
    ctx: AuthContext, project_id: uuid.UUID, page: int, page_size: int
) -> Page[ActivityOut]:
    project, _ = project_service.load(ctx, project_id)
    base = select(ActivityLog).where(
        ActivityLog.organization_id == ctx.org_id, ActivityLog.project_id == project.id
    )
    total = ctx.session.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = ctx.session.execute(
        select(ActivityLog, User.display_name)
        .outerjoin(User, User.id == ActivityLog.actor_id)
        .where(ActivityLog.organization_id == ctx.org_id, ActivityLog.project_id == project.id)
        .order_by(ActivityLog.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return Page[ActivityOut](
        items=[
            ActivityOut(
                id=a.id,
                project_id=a.project_id,
                actor_name=n,
                verb=a.verb,
                summary=a.summary,
                created_at=a.created_at,
            )
            for a, n in rows
        ],
        page=page,
        page_size=page_size,
        total=total,
    )


def list_notifications(
    ctx: AuthContext, unread_only: bool, page: int, page_size: int
) -> Page[NotificationOut]:
    cond = [Notification.user_id == ctx.user.id, Notification.organization_id == ctx.org_id]
    if unread_only:
        cond.append(Notification.read_at.is_(None))
    total = ctx.session.scalar(select(func.count()).select_from(Notification).where(*cond)) or 0
    rows = ctx.session.scalars(
        select(Notification)
        .where(*cond)
        .order_by(Notification.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return Page[NotificationOut](
        items=[
            NotificationOut(
                id=n.id,
                type=n.type,
                title=n.title,
                body=n.body,
                entity_type=n.entity_type,
                entity_id=n.entity_id,
                read=n.read_at is not None,
                created_at=n.created_at,
            )
            for n in rows
        ],
        page=page,
        page_size=page_size,
        total=total,
    )


def mark_read(ctx: AuthContext, notification_id: uuid.UUID) -> None:
    n = ctx.session.scalar(
        select(Notification).where(
            Notification.id == notification_id,
            Notification.user_id == ctx.user.id,
            Notification.organization_id == ctx.org_id,
        )
    )
    if n is None:
        raise not_found("Notification")
    if n.read_at is None:
        n.read_at = datetime.now(UTC)
        ctx.session.commit()


def mark_all_read(ctx: AuthContext) -> None:
    now = datetime.now(UTC)
    for n in ctx.session.scalars(
        select(Notification).where(
            Notification.user_id == ctx.user.id,
            Notification.organization_id == ctx.org_id,
            Notification.read_at.is_(None),
        )
    ):
        n.read_at = now
    ctx.session.commit()


def audit_logs(ctx: AuthContext, action: str | None, page: int, page_size: int) -> Page[AuditOut]:
    cond = [AuditLog.organization_id == ctx.org_id]
    if action:
        cond.append(AuditLog.action == action)
    total = ctx.session.scalar(select(func.count()).select_from(AuditLog).where(*cond)) or 0
    rows = ctx.session.execute(
        select(AuditLog, User.display_name)
        .outerjoin(User, User.id == AuditLog.actor_id)
        .where(*cond)
        .order_by(AuditLog.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return Page[AuditOut](
        items=[
            AuditOut(
                id=a.id,
                actor_id=a.actor_id,
                actor_name=n,
                action=a.action,
                entity_type=a.entity_type,
                entity_id=a.entity_id,
                ip=a.ip,
                request_id=a.request_id,
                created_at=a.created_at,
            )
            for a, n in rows
        ],
        page=page,
        page_size=page_size,
        total=total,
    )
