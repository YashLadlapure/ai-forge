"""Requirements, epics, stories, tasks, subtasks and bugs: CRUD, hierarchy, ranking, links."""

import uuid
from collections import defaultdict
from collections.abc import Sequence
from datetime import date
from typing import Any, cast

from sqlalchemy import CursorResult, func, or_, select
from sqlalchemy import update as sql_update
from sqlalchemy.orm import Session

from app.core.deps import AuthContext
from app.core.errors import AppError, bad_request, conflict, not_found
from app.core.permissions import Perm
from app.core.workflows import REQUIREMENT_STATUSES, template_for
from app.models import (
    Comment,
    Project,
    ProjectMember,
    Sprint,
    User,
    WorkItem,
    WorkItemLink,
)
from app.models import Milestone as MilestoneRow
from app.models.base import utcnow
from app.schemas.common import Page
from app.schemas.workspace import (
    CommentCreate,
    CommentOut,
    LinkCreate,
    LinkOut,
    WorkItemCreate,
    WorkItemMove,
    WorkItemOut,
    WorkItemUpdate,
)
from app.services import projects as project_service
from app.services.governance import notify, record_activity

# Which parent types a child type may have. Epics and requirements are top level.
PARENT_TYPES: dict[str, set[str]] = {
    "story": {"epic"},
    "task": {"story", "epic"},
    "subtask": {"task", "story", "bug"},
    "bug": {"epic", "story"},
}
SORTS = {
    "rank": WorkItem.rank,
    "created_at": WorkItem.created_at,
    "updated_at": WorkItem.updated_at,
    "priority": WorkItem.priority,
    "title": WorkItem.title,
}


def statuses_for(project: Project, item_type: str) -> list[str]:
    if item_type == "requirement":
        return list(REQUIREMENT_STATUSES)
    return [c.key for c in template_for(project.methodology).columns]


def final_status(project: Project) -> str:
    return template_for(project.methodology).final_column


def _load(ctx: AuthContext, project_id: uuid.UUID, need: Perm = Perm.PROJECT_VIEW) -> Project:
    return project_service.load(ctx, project_id, need)[0]


def _item(
    session: Session, org_id: uuid.UUID, project_id: uuid.UUID, item_id: uuid.UUID
) -> WorkItem:
    item = session.scalar(
        select(WorkItem).where(
            WorkItem.id == item_id,
            WorkItem.project_id == project_id,
            WorkItem.organization_id == org_id,
            WorkItem.deleted_at.is_(None),
        )
    )
    if item is None:
        raise not_found("Work item")
    return item


def _require_project_member(ctx: AuthContext, project_id: uuid.UUID, user_id: uuid.UUID) -> None:
    ok = ctx.session.scalar(
        select(ProjectMember.id).where(
            ProjectMember.project_id == project_id,
            ProjectMember.user_id == user_id,
            ProjectMember.organization_id == ctx.org_id,
        )
    )
    if ok is None:
        raise bad_request("Assignee must be a member of this project", "not_project_member")


def _check_sprint(ctx: AuthContext, project_id: uuid.UUID, sprint_id: uuid.UUID) -> None:
    sprint = ctx.session.scalar(
        select(Sprint).where(
            Sprint.id == sprint_id,
            Sprint.project_id == project_id,
            Sprint.organization_id == ctx.org_id,
        )
    )
    if sprint is None:
        raise bad_request("Sprint not found in this project", "invalid_sprint")
    if sprint.status == "completed":
        raise bad_request("Items cannot be added to a completed sprint", "sprint_completed")


def _check_milestone(ctx: AuthContext, project_id: uuid.UUID, milestone_id: uuid.UUID) -> None:
    found = ctx.session.scalar(
        select(MilestoneRow.id).where(
            MilestoneRow.id == milestone_id,
            MilestoneRow.project_id == project_id,
            MilestoneRow.organization_id == ctx.org_id,
        )
    )
    if found is None:
        raise bad_request("Milestone not found in this project", "invalid_milestone")


def _check_parent(
    ctx: AuthContext, project_id: uuid.UUID, item_type: str, parent_id: uuid.UUID
) -> None:
    allowed = PARENT_TYPES.get(item_type)
    if not allowed:
        raise bad_request(f"A {item_type} cannot have a parent", "invalid_parent")
    parent = _item(ctx.session, ctx.org_id, project_id, parent_id)
    if parent.type not in allowed:
        raise bad_request(
            f"A {item_type} must belong to one of: {', '.join(sorted(allowed))}", "invalid_parent"
        )


def _next_number(session: Session, project_id: uuid.UUID) -> int:
    row = session.execute(
        sql_update(Project)
        .where(Project.id == project_id)
        .values(item_counter=Project.item_counter + 1)
        .returning(Project.item_counter)
    ).scalar_one()
    return int(row)


def _max_rank(session: Session, project_id: uuid.UUID, status: str | None = None) -> float:
    q = select(func.max(WorkItem.rank)).where(WorkItem.project_id == project_id)
    if status is not None:
        q = q.where(WorkItem.status == status)
    return float(session.scalar(q) or 0.0)


def build_out(session: Session, project: Project, items: Sequence[WorkItem]) -> list[WorkItemOut]:
    """Batch-load names, parent keys and blocker counts so lists need a fixed number of queries."""
    if not items:
        return []
    user_ids = {i.reporter_id for i in items} | {i.assignee_id for i in items if i.assignee_id}
    names = {
        u.id: u.display_name for u in session.scalars(select(User).where(User.id.in_(user_ids)))
    }
    parent_ids = {i.parent_id for i in items if i.parent_id}
    parent_numbers = (
        {
            pid: n
            for pid, n in session.execute(
                select(WorkItem.id, WorkItem.number).where(WorkItem.id.in_(parent_ids))
            )
        }
        if parent_ids
        else {}
    )
    ids = [i.id for i in items]
    blockers: dict[uuid.UUID, int] = defaultdict(int)
    for to_id, count in session.execute(
        select(WorkItemLink.to_id, func.count())
        .join(WorkItem, WorkItem.id == WorkItemLink.from_id)
        .where(
            WorkItemLink.kind == "blocks",
            WorkItemLink.to_id.in_(ids),
            WorkItem.deleted_at.is_(None),
            WorkItem.status != final_status(project),
        )
        .group_by(WorkItemLink.to_id)
    ):
        blockers[to_id] = count
    return [
        WorkItemOut(
            id=i.id,
            key=f"{project.key}-{i.number}",
            number=i.number,
            type=i.type,
            title=i.title,
            description=i.description,
            acceptance_criteria=i.acceptance_criteria,
            requirement_kind=i.requirement_kind,
            parent_id=i.parent_id,
            parent_key=f"{project.key}-{parent_numbers[i.parent_id]}"
            if i.parent_id in parent_numbers
            else None,
            status=i.status,
            priority=i.priority,
            assignee_id=i.assignee_id,
            assignee_name=names.get(i.assignee_id) if i.assignee_id else None,
            reporter_id=i.reporter_id,
            reporter_name=names.get(i.reporter_id),
            story_points=i.story_points,
            sprint_id=i.sprint_id,
            milestone_id=i.milestone_id,
            due_date=i.due_date,
            labels=list(i.labels or []),
            rank=i.rank,
            row_version=i.row_version,
            blocked_by_open=blockers.get(i.id, 0),
            created_at=i.created_at,
            updated_at=i.updated_at,
        )
        for i in items
    ]


def _notify_assignee(ctx: AuthContext, project: Project, item: WorkItem) -> None:
    if item.assignee_id and item.assignee_id != ctx.user.id:
        notify(
            ctx.session,
            org_id=ctx.org_id,
            user_id=item.assignee_id,
            type_="work.assigned",
            title=f"{project.key}-{item.number} was assigned to you",
            body=item.title,
            entity_type="work_item",
            entity_id=item.id,
        )


def create(ctx: AuthContext, project_id: uuid.UUID, body: WorkItemCreate) -> WorkItemOut:
    project = _load(ctx, project_id, Perm.WORK_EDIT)
    s = ctx.session
    allowed = statuses_for(project, body.type)
    status = body.status or allowed[0]
    if status not in allowed:
        raise AppError(422, "invalid_status", f"Status must be one of: {', '.join(allowed)}")
    if body.parent_id:
        _check_parent(ctx, project_id, body.type, body.parent_id)
    if body.type != "requirement" and body.requirement_kind:
        raise bad_request("Only requirements have a requirement kind", "invalid_field")
    if body.type == "requirement" and body.requirement_kind is None:
        raise AppError(
            422, "requirement_kind_required", "Choose business, functional or non-functional"
        )
    if body.assignee_id:
        _require_project_member(ctx, project_id, body.assignee_id)
    if body.sprint_id:
        if not template_for(project.methodology).uses_sprints:
            raise bad_request("This methodology does not use sprints", "sprints_unsupported")
        _check_sprint(ctx, project_id, body.sprint_id)
    if body.milestone_id:
        _check_milestone(ctx, project_id, body.milestone_id)
    item = WorkItem(
        organization_id=ctx.org_id,
        project_id=project_id,
        number=_next_number(s, project_id),
        type=body.type,
        parent_id=body.parent_id,
        title=body.title.strip(),
        description=body.description,
        acceptance_criteria=body.acceptance_criteria,
        requirement_kind=body.requirement_kind,
        status=status,
        priority=body.priority,
        assignee_id=body.assignee_id,
        reporter_id=ctx.user.id,
        story_points=body.story_points,
        sprint_id=body.sprint_id,
        milestone_id=body.milestone_id,
        due_date=body.due_date,
        labels=sorted({label.strip() for label in body.labels if label.strip()}),
        rank=_max_rank(s, project_id) + 1024.0,
        completed_at=utcnow() if status == final_status(project) else None,
    )
    s.add(item)
    s.flush()
    record_activity(
        s,
        org_id=ctx.org_id,
        project_id=project_id,
        actor_id=ctx.user.id,
        verb="work.created",
        entity_type="work_item",
        entity_id=item.id,
        summary=f"{ctx.user.display_name} created {item.type} {project.key}-{item.number}: {item.title}",
    )
    _notify_assignee(ctx, project, item)
    s.commit()
    return build_out(s, project, [item])[0]


def list_items(
    ctx: AuthContext,
    project_id: uuid.UUID,
    *,
    type_: str | None,
    status: str | None,
    assignee_id: uuid.UUID | None,
    sprint_id: uuid.UUID | None,
    parent_id: uuid.UUID | None,
    milestone_id: uuid.UUID | None,
    q: str | None,
    backlog: bool,
    sort: str,
    page: int,
    page_size: int,
) -> Page[WorkItemOut]:
    project = _load(ctx, project_id)
    stmt = select(WorkItem).where(
        WorkItem.project_id == project_id,
        WorkItem.organization_id == ctx.org_id,
        WorkItem.deleted_at.is_(None),
    )
    if type_:
        stmt = stmt.where(WorkItem.type.in_(type_.split(",")))
    if status:
        stmt = stmt.where(WorkItem.status.in_(status.split(",")))
    if assignee_id:
        stmt = stmt.where(WorkItem.assignee_id == assignee_id)
    if sprint_id:
        stmt = stmt.where(WorkItem.sprint_id == sprint_id)
    if parent_id:
        stmt = stmt.where(WorkItem.parent_id == parent_id)
    if milestone_id:
        stmt = stmt.where(WorkItem.milestone_id == milestone_id)
    if backlog:  # deliverable work that is not scheduled into a sprint and not finished
        stmt = stmt.where(
            WorkItem.type.in_(["story", "task", "bug"]),
            WorkItem.sprint_id.is_(None),
            WorkItem.status != final_status(project),
        )
    if q:
        like = f"%{q.strip()}%"
        number = None
        tail = q.strip().rsplit("-", 1)[-1]
        if tail.isdigit():
            number = int(tail)
        stmt = stmt.where(
            or_(
                WorkItem.title.ilike(like),
                WorkItem.description.ilike(like),
                WorkItem.number == number,
            )
        )
    desc = sort.startswith("-")
    column = SORTS.get(sort.lstrip("-"), WorkItem.rank)
    stmt = stmt.order_by(column.desc() if desc else column.asc(), WorkItem.number)
    total = (
        ctx.session.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    )
    rows = ctx.session.scalars(stmt.offset((page - 1) * page_size).limit(page_size)).all()
    return Page(
        items=build_out(ctx.session, project, rows), page=page, page_size=page_size, total=total
    )


def get(ctx: AuthContext, project_id: uuid.UUID, item_id: uuid.UUID) -> WorkItemOut:
    project = _load(ctx, project_id)
    return build_out(ctx.session, project, [_item(ctx.session, ctx.org_id, project_id, item_id)])[0]


def update(
    ctx: AuthContext, project_id: uuid.UUID, item_id: uuid.UUID, body: WorkItemUpdate
) -> WorkItemOut:
    project = _load(ctx, project_id, Perm.WORK_EDIT)
    s = ctx.session
    item = _item(s, ctx.org_id, project_id, item_id)
    fields = body.model_dump(exclude_unset=True, exclude={"row_version", "clear"})
    for name in body.clear:
        fields[name] = None
    if "requirement_kind" in fields and item.type != "requirement":
        raise bad_request("Only requirements have a requirement kind", "invalid_field")
    if "status" in fields:
        allowed = statuses_for(project, item.type)
        if fields["status"] not in allowed:
            raise AppError(422, "invalid_status", f"Status must be one of: {', '.join(allowed)}")
    if fields.get("parent_id"):
        if fields["parent_id"] == item.id:
            raise bad_request("An item cannot be its own parent", "invalid_parent")
        _check_parent(ctx, project_id, item.type, fields["parent_id"])
    if fields.get("assignee_id"):
        _require_project_member(ctx, project_id, fields["assignee_id"])
    if fields.get("sprint_id"):
        if not template_for(project.methodology).uses_sprints:
            raise bad_request("This methodology does not use sprints", "sprints_unsupported")
        _check_sprint(ctx, project_id, fields["sprint_id"])
    if fields.get("milestone_id"):
        _check_milestone(ctx, project_id, fields["milestone_id"])
    if "labels" in fields and fields["labels"] is not None:
        fields["labels"] = sorted({label.strip() for label in fields["labels"] if label.strip()})
    if "title" in fields and fields["title"] is not None:
        fields["title"] = fields["title"].strip()
    # None means "not sent" for non-clearable fields; drop them so they are never nulled by accident.
    cleared = set(body.clear)
    fields = {k: v for k, v in fields.items() if v is not None or k in cleared}

    old_assignee = item.assignee_id
    old_status = item.status
    if "status" in fields and fields["status"] != old_status:
        fields["completed_at"] = utcnow() if fields["status"] == final_status(project) else None
    values: dict[str, Any] = {**fields, "row_version": WorkItem.row_version + 1}
    result = cast(
        CursorResult[Any],
        s.execute(
            sql_update(WorkItem)
            .where(WorkItem.id == item.id, WorkItem.row_version == body.row_version)
            .values(**values)
            .execution_options(synchronize_session=False)
        ),
    )
    if result.rowcount != 1:
        s.rollback()
        raise conflict(
            "This item was changed by someone else. Reload and try again.", "stale_version"
        )
    s.expire(item)
    if "status" in fields and fields["status"] != old_status:
        record_activity(
            s,
            org_id=ctx.org_id,
            project_id=project_id,
            actor_id=ctx.user.id,
            verb="work.status",
            entity_type="work_item",
            entity_id=item.id,
            summary=f"{ctx.user.display_name} moved {project.key}-{item.number} to {fields['status']}",
        )
    if item.assignee_id != old_assignee:
        record_activity(
            s,
            org_id=ctx.org_id,
            project_id=project_id,
            actor_id=ctx.user.id,
            verb="work.assigned",
            entity_type="work_item",
            entity_id=item.id,
            summary=f"{ctx.user.display_name} changed the assignee of {project.key}-{item.number}",
        )
        _notify_assignee(ctx, project, item)
    s.commit()
    return build_out(s, project, [item])[0]


def move(
    ctx: AuthContext, project_id: uuid.UUID, item_id: uuid.UUID, body: WorkItemMove
) -> WorkItemOut:
    """Kanban/backlog drag: change column and/or position. Last write wins (no version check)."""
    project = _load(ctx, project_id, Perm.WORK_EDIT)
    s = ctx.session
    item = _item(s, ctx.org_id, project_id, item_id)
    status = body.status or item.status
    if status not in statuses_for(project, item.type):
        raise AppError(422, "invalid_status", "Unknown status for this item type")
    if body.before_id:
        before = _item(s, ctx.org_id, project_id, body.before_id)
        prev = s.scalar(
            select(func.max(WorkItem.rank)).where(
                WorkItem.project_id == project_id,
                WorkItem.deleted_at.is_(None),
                WorkItem.id != item.id,
                WorkItem.rank < before.rank,
            )
        )
        item.rank = (prev + before.rank) / 2 if prev is not None else before.rank - 1024.0
    else:
        item.rank = _max_rank(s, project_id) + 1024.0
    changed = status != item.status
    if changed:
        item.completed_at = utcnow() if status == final_status(project) else None
    item.status = status
    item.row_version += 1
    if changed:
        record_activity(
            s,
            org_id=ctx.org_id,
            project_id=project_id,
            actor_id=ctx.user.id,
            verb="work.status",
            entity_type="work_item",
            entity_id=item.id,
            summary=f"{ctx.user.display_name} moved {project.key}-{item.number} to {status}",
        )
    s.commit()
    return build_out(s, project, [item])[0]


def delete(ctx: AuthContext, project_id: uuid.UUID, item_id: uuid.UUID) -> None:
    project = _load(ctx, project_id, Perm.WORK_EDIT)
    s = ctx.session
    item = _item(s, ctx.org_id, project_id, item_id)
    children = s.scalar(
        select(func.count())
        .select_from(WorkItem)
        .where(WorkItem.parent_id == item.id, WorkItem.deleted_at.is_(None))
    )
    if children:
        raise conflict("Remove or move the child items first", "has_children")
    from app.models.base import utcnow

    item.deleted_at = utcnow()
    record_activity(
        s,
        org_id=ctx.org_id,
        project_id=project_id,
        actor_id=ctx.user.id,
        verb="work.deleted",
        entity_type="work_item",
        entity_id=item.id,
        summary=f"{ctx.user.display_name} deleted {project.key}-{item.number}",
    )
    s.commit()


# ---- links (dependencies) ----------------------------------------------------------------


def _reaches(session: Session, project_id: uuid.UUID, start: uuid.UUID, target: uuid.UUID) -> bool:
    edges: dict[uuid.UUID, list[uuid.UUID]] = defaultdict(list)
    for f, t in session.execute(
        select(WorkItemLink.from_id, WorkItemLink.to_id).where(
            WorkItemLink.project_id == project_id, WorkItemLink.kind == "blocks"
        )
    ):
        edges[f].append(t)
    seen: set[uuid.UUID] = set()
    stack = [start]
    while stack:
        node = stack.pop()
        if node == target:
            return True
        if node in seen:
            continue
        seen.add(node)
        stack.extend(edges.get(node, []))
    return False


def add_link(
    ctx: AuthContext, project_id: uuid.UUID, item_id: uuid.UUID, body: LinkCreate
) -> LinkOut:
    project = _load(ctx, project_id, Perm.WORK_EDIT)
    s = ctx.session
    src = _item(s, ctx.org_id, project_id, item_id)
    dst = _item(s, ctx.org_id, project_id, body.to_id)
    if src.id == dst.id:
        raise bad_request("An item cannot be linked to itself", "invalid_link")
    if body.kind == "implements" and not (src.type != "requirement" and dst.type == "requirement"):
        raise bad_request("Only work can implement a requirement", "invalid_link")
    if body.kind == "blocks" and _reaches(s, project_id, dst.id, src.id):
        raise conflict("That dependency would create a cycle", "dependency_cycle")
    exists = s.scalar(
        select(WorkItemLink.id).where(
            WorkItemLink.from_id == src.id,
            WorkItemLink.to_id == dst.id,
            WorkItemLink.kind == body.kind,
        )
    )
    if exists:
        raise conflict("These items are already linked", "duplicate_link")
    link = WorkItemLink(
        organization_id=ctx.org_id,
        project_id=project_id,
        from_id=src.id,
        to_id=dst.id,
        kind=body.kind,
    )
    s.add(link)
    s.commit()
    return LinkOut(
        id=link.id,
        kind=link.kind,
        direction="outgoing",
        other_id=dst.id,
        other_key=f"{project.key}-{dst.number}",
        other_title=dst.title,
        other_status=dst.status,
    )


def list_links(ctx: AuthContext, project_id: uuid.UUID, item_id: uuid.UUID) -> list[LinkOut]:
    project = _load(ctx, project_id)
    s = ctx.session
    item = _item(s, ctx.org_id, project_id, item_id)
    out: list[LinkOut] = []
    links = s.scalars(
        select(WorkItemLink).where(
            WorkItemLink.project_id == project_id,
            or_(WorkItemLink.from_id == item.id, WorkItemLink.to_id == item.id),
        )
    ).all()
    others = {
        w.id: w
        for w in s.scalars(
            select(WorkItem).where(
                WorkItem.id.in_({x for lk in links for x in (lk.from_id, lk.to_id)} - {item.id}),
                WorkItem.deleted_at.is_(None),
            )
        )
    }
    for lk in links:
        outgoing = lk.from_id == item.id
        other = others.get(lk.to_id if outgoing else lk.from_id)
        if other is None:
            continue
        out.append(
            LinkOut(
                id=lk.id,
                kind=lk.kind,
                direction="outgoing" if outgoing else "incoming",
                other_id=other.id,
                other_key=f"{project.key}-{other.number}",
                other_title=other.title,
                other_status=other.status,
            )
        )
    return out


def remove_link(
    ctx: AuthContext, project_id: uuid.UUID, item_id: uuid.UUID, link_id: uuid.UUID
) -> None:
    _load(ctx, project_id, Perm.WORK_EDIT)
    s = ctx.session
    link = s.scalar(
        select(WorkItemLink).where(
            WorkItemLink.id == link_id,
            WorkItemLink.project_id == project_id,
            WorkItemLink.organization_id == ctx.org_id,
            or_(WorkItemLink.from_id == item_id, WorkItemLink.to_id == item_id),
        )
    )
    if link is None:
        raise not_found("Link")
    s.delete(link)
    s.commit()


# ---- comments ----------------------------------------------------------------------------


def list_comments(
    ctx: AuthContext, project_id: uuid.UUID, entity_type: str, entity_id: uuid.UUID
) -> list[CommentOut]:
    rows = ctx.session.execute(
        select(Comment, User.display_name)
        .join(User, User.id == Comment.author_id)
        .where(
            Comment.project_id == project_id,
            Comment.organization_id == ctx.org_id,
            Comment.entity_type == entity_type,
            Comment.entity_id == entity_id,
        )
        .order_by(Comment.created_at)
    ).all()
    return [
        CommentOut(
            id=c.id, author_id=c.author_id, author_name=name, body=c.body, created_at=c.created_at
        )
        for c, name in rows
    ]


def add_comment(
    ctx: AuthContext,
    project_id: uuid.UUID,
    entity_type: str,
    entity_id: uuid.UUID,
    body: CommentCreate,
    *,
    label: str,
    notify_users: Sequence[uuid.UUID],
) -> CommentOut:
    s = ctx.session
    c = Comment(
        organization_id=ctx.org_id,
        project_id=project_id,
        entity_type=entity_type,
        entity_id=entity_id,
        author_id=ctx.user.id,
        body=body.body.strip(),
    )
    s.add(c)
    for uid in {u for u in notify_users if u != ctx.user.id}:
        notify(
            s,
            org_id=ctx.org_id,
            user_id=uid,
            type_="comment.added",
            title=f"{ctx.user.display_name} commented on {label}",
            body=c.body[:200],
            entity_type=entity_type,
            entity_id=entity_id,
        )
    s.commit()
    return CommentOut(
        id=c.id,
        author_id=c.author_id,
        author_name=ctx.user.display_name,
        body=c.body,
        created_at=c.created_at,
    )


def comment_on_item(
    ctx: AuthContext, project_id: uuid.UUID, item_id: uuid.UUID, body: CommentCreate
) -> CommentOut:
    project = _load(ctx, project_id)  # any project member may comment, including viewers
    item = _item(ctx.session, ctx.org_id, project_id, item_id)
    recipients = [u for u in (item.assignee_id, item.reporter_id) if u]
    return add_comment(
        ctx,
        project_id,
        "work_item",
        item.id,
        body,
        label=f"{project.key}-{item.number}",
        notify_users=recipients,
    )


def item_comments(ctx: AuthContext, project_id: uuid.UUID, item_id: uuid.UUID) -> list[CommentOut]:
    _load(ctx, project_id)
    item = _item(ctx.session, ctx.org_id, project_id, item_id)
    return list_comments(ctx, project_id, "work_item", item.id)


def today() -> date:
    return date.today()
