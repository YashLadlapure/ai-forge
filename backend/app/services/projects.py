"""Project lifecycle, objectives/scope and membership."""

import uuid
from datetime import UTC, date, datetime
from typing import Any, cast

from sqlalchemy import CursorResult, func, or_, select
from sqlalchemy import update as sql_update

from app.core.deps import AuthContext
from app.core.errors import AppError, bad_request, conflict, forbidden, not_found
from app.core.permissions import PROJECT_ROLES, Perm, project_permissions
from app.models import OrganizationMember, Project, ProjectMember, User
from app.repositories import projects as repo
from app.schemas.common import Page
from app.schemas.project import (
    Capabilities,
    MemberAdd,
    ProjectCreate,
    ProjectMemberOut,
    ProjectOut,
    ProjectUpdate,
)
from app.services.governance import notify, record_activity, record_audit

SORTS = {
    "name": Project.name,
    "created_at": Project.created_at,
    "updated_at": Project.updated_at,
    "target_date": Project.target_date,
}


def is_delayed(project: Project) -> bool:
    return (
        project.status in ("planning", "active")
        and project.target_date is not None
        and project.target_date < date.today()
    )


def _check_roles(roles: list[str]) -> list[str]:
    bad = [r for r in roles if r not in PROJECT_ROLES]
    if bad:
        raise AppError(422, "invalid_role", f"Unknown project role: {bad[0]}")
    return sorted(set(roles))


def _out(project: Project, member: ProjectMember, count: int) -> ProjectOut:
    perms = project_permissions(member.roles)
    return ProjectOut(
        id=project.id,
        key=project.key,
        name=project.name,
        description=project.description,
        objectives=project.objectives,
        scope=project.scope,
        status=project.status,
        health=project.health,
        methodology=project.methodology,
        start_date=project.start_date,
        target_date=project.target_date,
        is_delayed=is_delayed(project),
        row_version=project.row_version,
        member_count=count,
        created_at=project.created_at,
        updated_at=project.updated_at,
        my_roles=list(member.roles),
        capabilities=Capabilities(
            can_edit=Perm.PROJECT_EDIT in perms,
            can_manage_members=Perm.PROJECT_MANAGE_MEMBERS in perms,
        ),
    )


def load(
    ctx: AuthContext, project_id: uuid.UUID, need: Perm = Perm.PROJECT_VIEW
) -> tuple[Project, ProjectMember]:
    """Return the project if the caller is a member. Non-members get 404 (existence is hidden)."""
    found = repo.get_with_membership(ctx.session, ctx.org_id, ctx.user.id, project_id)
    if found is None:
        raise not_found("Project")
    if need not in project_permissions(found[1].roles):
        raise forbidden()
    return found


def _org_member_or_400(ctx: AuthContext, user_id: uuid.UUID) -> User:
    user = ctx.session.scalar(
        select(User)
        .join(OrganizationMember, OrganizationMember.user_id == User.id)
        .where(
            OrganizationMember.organization_id == ctx.org_id,
            User.id == user_id,
            User.is_active.is_(True),
        )
    )
    if user is None:
        raise bad_request("User is not an active member of this organization", "not_org_member")
    return user


def create(ctx: AuthContext, body: ProjectCreate) -> ProjectOut:
    s = ctx.session
    if repo.key_exists(s, ctx.org_id, body.key):
        raise conflict("A project with this key already exists", "project_key_taken")
    if body.start_date and body.target_date and body.target_date < body.start_date:
        raise AppError(422, "invalid_dates", "Target date cannot be before start date")

    roles_by_user: dict[uuid.UUID, set[str]] = {ctx.user.id: {"project_manager"}}
    for m in body.members:
        _org_member_or_400(ctx, m.user_id)
        roles_by_user.setdefault(m.user_id, set()).update(_check_roles(m.roles))

    project = Project(
        organization_id=ctx.org_id,
        key=body.key,
        name=body.name.strip(),
        description=body.description,
        objectives=body.objectives,
        scope=body.scope,
        methodology=body.methodology,
        start_date=body.start_date,
        target_date=body.target_date,
        created_by=ctx.user.id,
    )
    s.add(project)
    s.flush()
    creator_member: ProjectMember | None = None
    for uid, roles in roles_by_user.items():
        pm = ProjectMember(
            organization_id=ctx.org_id, project_id=project.id, user_id=uid, roles=sorted(roles)
        )
        s.add(pm)
        if uid == ctx.user.id:
            creator_member = pm
        else:
            notify(
                s,
                org_id=ctx.org_id,
                user_id=uid,
                type_="project.member_added",
                title=f"You were added to {project.name}",
                entity_type="project",
                entity_id=project.id,
            )
    from app.services.workflow import ensure_stages  # local import: workflow depends on this module

    ensure_stages(s, project)
    record_audit(
        s,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action="project.created",
        entity_type="project",
        entity_id=project.id,
        after={"key": project.key, "name": project.name, "methodology": project.methodology},
    )
    record_activity(
        s,
        org_id=ctx.org_id,
        project_id=project.id,
        actor_id=ctx.user.id,
        verb="created",
        entity_type="project",
        entity_id=project.id,
        summary=f"{ctx.user.display_name} created project {project.name}",
    )
    s.commit()
    assert creator_member is not None
    return _out(project, creator_member, len(roles_by_user))


def list_projects(
    ctx: AuthContext,
    *,
    q: str | None,
    status: str | None,
    health: str | None,
    methodology: str | None,
    sort: str,
    page: int,
    page_size: int,
) -> Page[ProjectOut]:
    s = ctx.session
    stmt = repo.visible_projects(ctx.org_id, ctx.user.id)
    if q:
        like = f"%{q.strip().lower()}%"
        stmt = stmt.where(
            or_(func.lower(Project.name).like(like), func.lower(Project.key).like(like))
        )
    if status:
        stmt = stmt.where(Project.status == status)
    else:
        stmt = stmt.where(Project.status != "archived")
    if health:
        stmt = stmt.where(Project.health == health)
    if methodology:
        stmt = stmt.where(Project.methodology == methodology)

    desc = sort.startswith("-")
    column = SORTS.get(sort.lstrip("-"))
    if column is None:
        raise AppError(422, "invalid_sort", "Unsupported sort field")
    stmt = stmt.order_by(column.desc() if desc else column.asc(), Project.id)

    total = s.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    rows = s.execute(stmt.offset((page - 1) * page_size).limit(page_size)).all()
    counts = repo.member_counts(s, ctx.org_id, [p.id for p, _ in rows])
    return Page[ProjectOut](
        items=[_out(p, m, counts.get(p.id, 0)) for p, m in rows],
        page=page,
        page_size=page_size,
        total=total,
    )


def get(ctx: AuthContext, project_id: uuid.UUID) -> ProjectOut:
    project, member = load(ctx, project_id)
    count = repo.member_counts(ctx.session, ctx.org_id, [project.id]).get(project.id, 0)
    return _out(project, member, count)


def update(ctx: AuthContext, project_id: uuid.UUID, body: ProjectUpdate) -> ProjectOut:
    s = ctx.session
    project, member = load(ctx, project_id, Perm.PROJECT_EDIT)
    changes = body.model_dump(exclude={"row_version"}, exclude_unset=True)
    for required in ("name", "status", "health"):
        if required in changes and changes[required] is None:
            raise AppError(422, "invalid_field", f"{required} cannot be empty")
    start = changes.get("start_date", project.start_date)
    target = changes.get("target_date", project.target_date)
    if start and target and target < start:
        raise AppError(422, "invalid_dates", "Target date cannot be before start date")

    before: dict[str, object] = {k: str(getattr(project, k)) for k in changes}
    # Atomic compare-and-swap on row_version (optimistic concurrency).
    result = s.execute(
        sql_update(Project)
        .where(
            Project.id == project.id,
            Project.organization_id == ctx.org_id,
            Project.row_version == body.row_version,
        )
        .values(**changes, row_version=body.row_version + 1, updated_at=datetime.now(UTC))
    )
    if cast("CursorResult[Any]", result).rowcount != 1:
        s.rollback()
        raise conflict(
            "This project was changed by someone else. Reload and try again.", "stale_version"
        )
    s.expire(project)
    s.refresh(project)
    record_audit(
        s,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action="project.updated",
        entity_type="project",
        entity_id=project.id,
        before=before,
        after={k: str(v) for k, v in changes.items()},
    )
    record_activity(
        s,
        org_id=ctx.org_id,
        project_id=project.id,
        actor_id=ctx.user.id,
        verb="updated",
        entity_type="project",
        entity_id=project.id,
        summary=f"{ctx.user.display_name} updated {', '.join(sorted(changes))}",
    )
    s.commit()
    count = repo.member_counts(s, ctx.org_id, [project.id]).get(project.id, 0)
    return _out(project, member, count)


def archive(ctx: AuthContext, project_id: uuid.UUID) -> None:
    project, _ = load(ctx, project_id, Perm.PROJECT_EDIT)
    project.status = "archived"
    project.deleted_at = datetime.now(UTC)
    project.row_version += 1
    record_audit(
        ctx.session,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action="project.archived",
        entity_type="project",
        entity_id=project.id,
    )
    ctx.session.commit()


# ---- membership -----------------------------------------------------------------------------


def list_members(ctx: AuthContext, project_id: uuid.UUID) -> list[ProjectMemberOut]:
    project, _ = load(ctx, project_id)
    rows = ctx.session.execute(
        select(ProjectMember, User)
        .join(User, User.id == ProjectMember.user_id)
        .where(ProjectMember.organization_id == ctx.org_id, ProjectMember.project_id == project.id)
        .order_by(User.display_name)
    ).all()
    return [
        ProjectMemberOut(
            user_id=u.id, email=u.email, display_name=u.display_name, roles=list(m.roles)
        )
        for m, u in rows
    ]


def _pm_count(ctx: AuthContext, project_id: uuid.UUID) -> int:
    rows = ctx.session.scalars(
        select(ProjectMember.roles).where(
            ProjectMember.organization_id == ctx.org_id, ProjectMember.project_id == project_id
        )
    ).all()
    return sum(1 for roles in rows if "project_manager" in roles)


def _member_row(ctx: AuthContext, project_id: uuid.UUID, user_id: uuid.UUID) -> ProjectMember:
    row = ctx.session.scalar(
        select(ProjectMember).where(
            ProjectMember.organization_id == ctx.org_id,
            ProjectMember.project_id == project_id,
            ProjectMember.user_id == user_id,
        )
    )
    if row is None:
        raise not_found("Project member")
    return row


def add_member(ctx: AuthContext, project_id: uuid.UUID, body: MemberAdd) -> None:
    project, _ = load(ctx, project_id, Perm.PROJECT_MANAGE_MEMBERS)
    user = _org_member_or_400(ctx, body.user_id)
    roles = _check_roles(body.roles)
    exists = ctx.session.scalar(
        select(ProjectMember.id).where(
            ProjectMember.project_id == project.id, ProjectMember.user_id == user.id
        )
    )
    if exists:
        raise conflict("User is already a project member", "already_member")
    ctx.session.add(
        ProjectMember(
            organization_id=ctx.org_id, project_id=project.id, user_id=user.id, roles=roles
        )
    )
    notify(
        ctx.session,
        org_id=ctx.org_id,
        user_id=user.id,
        type_="project.member_added",
        title=f"You were added to {project.name}",
        entity_type="project",
        entity_id=project.id,
    )
    record_audit(
        ctx.session,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action="project.member_added",
        entity_type="project",
        entity_id=project.id,
        after={"user_id": str(user.id), "roles": roles},
    )
    record_activity(
        ctx.session,
        org_id=ctx.org_id,
        project_id=project.id,
        actor_id=ctx.user.id,
        verb="member_added",
        entity_type="user",
        entity_id=user.id,
        summary=f"{ctx.user.display_name} added {user.display_name} to the project",
    )
    ctx.session.commit()


def update_member_roles(
    ctx: AuthContext, project_id: uuid.UUID, user_id: uuid.UUID, roles: list[str]
) -> None:
    project, _ = load(ctx, project_id, Perm.PROJECT_MANAGE_MEMBERS)
    roles = _check_roles(roles)
    row = _member_row(ctx, project.id, user_id)
    if (
        "project_manager" in row.roles
        and "project_manager" not in roles
        and _pm_count(ctx, project.id) <= 1
    ):
        raise bad_request("A project needs at least one project manager", "last_project_manager")
    before = list(row.roles)
    row.roles = roles
    record_audit(
        ctx.session,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action="project.member_roles_changed",
        entity_type="project",
        entity_id=project.id,
        before={"roles": before},
        after={"user_id": str(user_id), "roles": roles},
    )
    record_activity(
        ctx.session,
        org_id=ctx.org_id,
        project_id=project.id,
        actor_id=ctx.user.id,
        verb="member_roles_changed",
        entity_type="user",
        entity_id=user_id,
        summary=f"{ctx.user.display_name} changed a member's project roles",
    )
    ctx.session.commit()


def remove_member(ctx: AuthContext, project_id: uuid.UUID, user_id: uuid.UUID) -> None:
    project, _ = load(ctx, project_id, Perm.PROJECT_MANAGE_MEMBERS)
    row = _member_row(ctx, project.id, user_id)
    if "project_manager" in row.roles and _pm_count(ctx, project.id) <= 1:
        raise bad_request("A project needs at least one project manager", "last_project_manager")
    ctx.session.delete(row)
    notify(
        ctx.session,
        org_id=ctx.org_id,
        user_id=user_id,
        type_="project.member_removed",
        title=f"You were removed from {project.name}",
        entity_type="project",
        entity_id=project.id,
    )
    record_audit(
        ctx.session,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action="project.member_removed",
        entity_type="project",
        entity_id=project.id,
        after={"user_id": str(user_id)},
    )
    record_activity(
        ctx.session,
        org_id=ctx.org_id,
        project_id=project.id,
        actor_id=ctx.user.id,
        verb="member_removed",
        entity_type="user",
        entity_id=user_id,
        summary=f"{ctx.user.display_name} removed a member from the project",
    )
    ctx.session.commit()
