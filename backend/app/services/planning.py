"""Sprints, milestones and the Kanban board."""

import uuid
from datetime import date

from sqlalchemy import case, func, select

from app.core.deps import AuthContext
from app.core.errors import bad_request, conflict, not_found
from app.core.permissions import Perm
from app.core.workflows import template_for
from app.models import Milestone, Project, Sprint, WorkItem
from app.schemas.workspace import (
    BoardColumn,
    BoardOut,
    MilestoneCreate,
    MilestoneOut,
    MilestoneUpdate,
    SprintComplete,
    SprintCreate,
    SprintItems,
    SprintOut,
    SprintUpdate,
)
from app.services import projects as project_service
from app.services import workitems
from app.services.governance import notify, record_activity


def _load(ctx: AuthContext, project_id: uuid.UUID, need: Perm = Perm.PROJECT_VIEW) -> Project:
    return project_service.load(ctx, project_id, need)[0]


def _require_sprints(project: Project) -> None:
    if not template_for(project.methodology).uses_sprints:
        raise bad_request(
            f"The {project.methodology.replace('_', ' ')} methodology does not use sprints",
            "sprints_unsupported",
        )


def _sprint(ctx: AuthContext, project_id: uuid.UUID, sprint_id: uuid.UUID) -> Sprint:
    sprint = ctx.session.scalar(
        select(Sprint).where(
            Sprint.id == sprint_id,
            Sprint.project_id == project_id,
            Sprint.organization_id == ctx.org_id,
        )
    )
    if sprint is None:
        raise not_found("Sprint")
    return sprint


def _check_dates(start: date | None, end: date | None) -> None:
    if start and end and end < start:
        raise bad_request("The end date cannot be before the start date", "invalid_dates")


def sprint_out(ctx: AuthContext, project: Project, sprints: list[Sprint]) -> list[SprintOut]:
    if not sprints:
        return []
    final = workitems.final_status(project)
    rows = ctx.session.execute(
        select(
            WorkItem.sprint_id,
            func.count(),
            func.sum(case((WorkItem.status == final, 1), else_=0)),
            func.coalesce(func.sum(WorkItem.story_points), 0),
            func.coalesce(
                func.sum(case((WorkItem.status == final, WorkItem.story_points), else_=0)), 0
            ),
        )
        .where(WorkItem.sprint_id.in_([s.id for s in sprints]), WorkItem.deleted_at.is_(None))
        .group_by(WorkItem.sprint_id)
    ).all()
    stats = {r[0]: r for r in rows}
    out = []
    for sp in sprints:
        r = stats.get(sp.id)
        out.append(
            SprintOut(
                id=sp.id,
                name=sp.name,
                goal=sp.goal,
                status=sp.status,
                start_date=sp.start_date,
                end_date=sp.end_date,
                item_count=int(r[1]) if r else 0,
                done_count=int(r[2] or 0) if r else 0,
                points_total=int(r[3]) if r else 0,
                points_done=int(r[4] or 0) if r else 0,
            )
        )
    return out


def list_sprints(ctx: AuthContext, project_id: uuid.UUID) -> list[SprintOut]:
    project = _load(ctx, project_id)
    sprints = list(
        ctx.session.scalars(
            select(Sprint)
            .where(Sprint.project_id == project_id, Sprint.organization_id == ctx.org_id)
            .order_by(Sprint.created_at)
        )
    )
    return sprint_out(ctx, project, sprints)


def create_sprint(ctx: AuthContext, project_id: uuid.UUID, body: SprintCreate) -> SprintOut:
    project = _load(ctx, project_id, Perm.SPRINT_MANAGE)
    _require_sprints(project)
    _check_dates(body.start_date, body.end_date)
    sprint = Sprint(
        organization_id=ctx.org_id,
        project_id=project_id,
        name=body.name.strip(),
        goal=body.goal,
        start_date=body.start_date,
        end_date=body.end_date,
    )
    ctx.session.add(sprint)
    ctx.session.commit()
    return sprint_out(ctx, project, [sprint])[0]


def update_sprint(
    ctx: AuthContext, project_id: uuid.UUID, sprint_id: uuid.UUID, body: SprintUpdate
) -> SprintOut:
    project = _load(ctx, project_id, Perm.SPRINT_MANAGE)
    sprint = _sprint(ctx, project_id, sprint_id)
    if sprint.status == "completed":
        raise conflict("A completed sprint cannot be edited", "sprint_completed")
    for k, v in body.model_dump(exclude_unset=True).items():
        if v is not None:
            setattr(sprint, k, v)
    _check_dates(sprint.start_date, sprint.end_date)
    ctx.session.commit()
    return sprint_out(ctx, project, [sprint])[0]


def start_sprint(ctx: AuthContext, project_id: uuid.UUID, sprint_id: uuid.UUID) -> SprintOut:
    project = _load(ctx, project_id, Perm.SPRINT_MANAGE)
    s = ctx.session
    sprint = _sprint(ctx, project_id, sprint_id)
    if sprint.status != "planned":
        raise conflict("Only a planned sprint can be started", "invalid_sprint_state")
    active = s.scalar(
        select(Sprint.id).where(Sprint.project_id == project_id, Sprint.status == "active")
    )
    if active:
        raise conflict(
            "Another sprint is already active. Complete it first.", "sprint_already_active"
        )
    count = (
        s.scalar(
            select(func.count())
            .select_from(WorkItem)
            .where(WorkItem.sprint_id == sprint.id, WorkItem.deleted_at.is_(None))
        )
        or 0
    )
    if count == 0:
        raise bad_request("Add at least one item before starting the sprint", "empty_sprint")
    sprint.status = "active"
    sprint.start_date = sprint.start_date or date.today()
    record_activity(
        s,
        org_id=ctx.org_id,
        project_id=project_id,
        actor_id=ctx.user.id,
        verb="sprint.started",
        entity_type="sprint",
        entity_id=sprint.id,
        summary=f"{ctx.user.display_name} started {sprint.name} with {count} items",
    )
    for uid in {
        a
        for a in s.scalars(
            select(WorkItem.assignee_id).where(
                WorkItem.sprint_id == sprint.id, WorkItem.assignee_id.is_not(None)
            )
        )
        if a and a != ctx.user.id
    }:
        notify(
            s,
            org_id=ctx.org_id,
            user_id=uid,
            type_="sprint.started",
            title=f"{sprint.name} has started",
            body=project.name,
            entity_type="sprint",
            entity_id=sprint.id,
        )
    s.commit()
    return sprint_out(ctx, project, [sprint])[0]


def complete_sprint(
    ctx: AuthContext, project_id: uuid.UUID, sprint_id: uuid.UUID, body: SprintComplete
) -> SprintOut:
    project = _load(ctx, project_id, Perm.SPRINT_MANAGE)
    s = ctx.session
    sprint = _sprint(ctx, project_id, sprint_id)
    if sprint.status != "active":
        raise conflict("Only an active sprint can be completed", "invalid_sprint_state")
    target: Sprint | None = None
    if body.move_unfinished_to:
        target = _sprint(ctx, project_id, body.move_unfinished_to)
        if target.status != "planned":
            raise bad_request(
                "Unfinished items can only move to a planned sprint", "invalid_target"
            )
    unfinished = s.scalars(
        select(WorkItem).where(
            WorkItem.sprint_id == sprint.id,
            WorkItem.deleted_at.is_(None),
            WorkItem.status != workitems.final_status(project),
        )
    ).all()
    for item in unfinished:
        item.sprint_id = target.id if target else None
        item.row_version += 1
    sprint.status = "completed"
    sprint.end_date = sprint.end_date or date.today()
    record_activity(
        s,
        org_id=ctx.org_id,
        project_id=project_id,
        actor_id=ctx.user.id,
        verb="sprint.completed",
        entity_type="sprint",
        entity_id=sprint.id,
        summary=f"{ctx.user.display_name} completed {sprint.name}; {len(unfinished)} unfinished items moved",
    )
    s.commit()
    return sprint_out(ctx, project, [sprint])[0]


def add_items(
    ctx: AuthContext, project_id: uuid.UUID, sprint_id: uuid.UUID, body: SprintItems
) -> SprintOut:
    project = _load(ctx, project_id, Perm.SPRINT_MANAGE)
    s = ctx.session
    sprint = _sprint(ctx, project_id, sprint_id)
    if sprint.status == "completed":
        raise conflict("A completed sprint cannot be changed", "sprint_completed")
    items = s.scalars(
        select(WorkItem).where(
            WorkItem.id.in_(body.item_ids),
            WorkItem.project_id == project_id,
            WorkItem.organization_id == ctx.org_id,
            WorkItem.deleted_at.is_(None),
            WorkItem.type.in_(["story", "task", "bug"]),
        )
    ).all()
    if len(items) != len(set(body.item_ids)):
        raise bad_request(
            "Some items were not found or cannot be scheduled (only stories, tasks and bugs)",
            "invalid_items",
        )
    for item in items:
        item.sprint_id = sprint.id
        item.row_version += 1
    s.commit()
    return sprint_out(ctx, project, [sprint])[0]


def remove_items(
    ctx: AuthContext, project_id: uuid.UUID, sprint_id: uuid.UUID, body: SprintItems
) -> SprintOut:
    project = _load(ctx, project_id, Perm.SPRINT_MANAGE)
    s = ctx.session
    sprint = _sprint(ctx, project_id, sprint_id)
    if sprint.status == "completed":
        raise conflict("A completed sprint cannot be changed", "sprint_completed")
    for item in s.scalars(
        select(WorkItem).where(
            WorkItem.id.in_(body.item_ids),
            WorkItem.sprint_id == sprint.id,
            WorkItem.organization_id == ctx.org_id,
        )
    ):
        item.sprint_id = None
        item.row_version += 1
    s.commit()
    return sprint_out(ctx, project, [sprint])[0]


# ---- milestones --------------------------------------------------------------------------


def _milestone_out(ctx: AuthContext, project: Project, rows: list[Milestone]) -> list[MilestoneOut]:
    if not rows:
        return []
    final = workitems.final_status(project)
    stats = {
        r[0]: r
        for r in ctx.session.execute(
            select(
                WorkItem.milestone_id,
                func.count(),
                func.sum(case((WorkItem.status == final, 1), else_=0)),
            )
            .where(WorkItem.milestone_id.in_([m.id for m in rows]), WorkItem.deleted_at.is_(None))
            .group_by(WorkItem.milestone_id)
        )
    }
    today = date.today()
    return [
        MilestoneOut(
            id=m.id,
            name=m.name,
            description=m.description,
            due_date=m.due_date,
            status=m.status,
            is_overdue=m.status == "open" and m.due_date < today,
            item_count=int(stats[m.id][1]) if m.id in stats else 0,
            done_count=int(stats[m.id][2] or 0) if m.id in stats else 0,
        )
        for m in rows
    ]


def list_milestones(ctx: AuthContext, project_id: uuid.UUID) -> list[MilestoneOut]:
    project = _load(ctx, project_id)
    rows = list(
        ctx.session.scalars(
            select(Milestone)
            .where(Milestone.project_id == project_id, Milestone.organization_id == ctx.org_id)
            .order_by(Milestone.due_date)
        )
    )
    return _milestone_out(ctx, project, rows)


def create_milestone(
    ctx: AuthContext, project_id: uuid.UUID, body: MilestoneCreate
) -> MilestoneOut:
    project = _load(ctx, project_id, Perm.PROJECT_EDIT)
    m = Milestone(
        organization_id=ctx.org_id,
        project_id=project_id,
        name=body.name.strip(),
        description=body.description,
        due_date=body.due_date,
    )
    ctx.session.add(m)
    record_activity(
        ctx.session,
        org_id=ctx.org_id,
        project_id=project_id,
        actor_id=ctx.user.id,
        verb="milestone.created",
        entity_type="milestone",
        entity_id=m.id,
        summary=f"{ctx.user.display_name} added milestone {m.name}",
    )
    ctx.session.commit()
    return _milestone_out(ctx, project, [m])[0]


def _milestone(ctx: AuthContext, project_id: uuid.UUID, milestone_id: uuid.UUID) -> Milestone:
    m = ctx.session.scalar(
        select(Milestone).where(
            Milestone.id == milestone_id,
            Milestone.project_id == project_id,
            Milestone.organization_id == ctx.org_id,
        )
    )
    if m is None:
        raise not_found("Milestone")
    return m


def update_milestone(
    ctx: AuthContext, project_id: uuid.UUID, milestone_id: uuid.UUID, body: MilestoneUpdate
) -> MilestoneOut:
    project = _load(ctx, project_id, Perm.PROJECT_EDIT)
    m = _milestone(ctx, project_id, milestone_id)
    for k, v in body.model_dump(exclude_unset=True).items():
        if v is not None:
            setattr(m, k, v)
    ctx.session.commit()
    return _milestone_out(ctx, project, [m])[0]


def delete_milestone(ctx: AuthContext, project_id: uuid.UUID, milestone_id: uuid.UUID) -> None:
    _load(ctx, project_id, Perm.PROJECT_EDIT)
    m = _milestone(ctx, project_id, milestone_id)
    for item in ctx.session.scalars(select(WorkItem).where(WorkItem.milestone_id == m.id)):
        item.milestone_id = None
    ctx.session.delete(m)
    ctx.session.commit()


# ---- board -------------------------------------------------------------------------------


def board(
    ctx: AuthContext, project_id: uuid.UUID, sprint_id: uuid.UUID | None, all_items: bool
) -> BoardOut:
    project = _load(ctx, project_id)
    tpl = template_for(project.methodology)
    s = ctx.session
    sprint: Sprint | None = None
    if tpl.uses_sprints and not all_items:
        sprint = (
            _sprint(ctx, project_id, sprint_id)
            if sprint_id
            else s.scalar(
                select(Sprint).where(Sprint.project_id == project_id, Sprint.status == "active")
            )
        )
    stmt = select(WorkItem).where(
        WorkItem.project_id == project_id,
        WorkItem.organization_id == ctx.org_id,
        WorkItem.deleted_at.is_(None),
        WorkItem.type.in_(["story", "task", "bug", "subtask"]),
    )
    if tpl.uses_sprints and not all_items:
        # With sprints the board shows the chosen/active sprint; with none active it is empty.
        stmt = (
            stmt.where(WorkItem.sprint_id == sprint.id)
            if sprint
            else stmt.where(WorkItem.id.is_(None))
        )
    items = workitems.build_out(s, project, s.scalars(stmt.order_by(WorkItem.rank)).all())
    return BoardOut(
        columns=[
            BoardColumn(key=c.key, name=c.name, items=[i for i in items if i.status == c.key])
            for c in tpl.columns
        ],
        sprint_id=sprint.id if sprint else None,
        sprint_name=sprint.name if sprint else None,
        uses_sprints=tpl.uses_sprints,
    )
