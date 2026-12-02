"""Cross-team visibility: one aggregate view of a project's work, sprint, artifacts and phase."""

import uuid
from datetime import date

from sqlalchemy import func, select

from app.core.deps import AuthContext
from app.models import Artifact, Sprint, User, WorkItem
from app.schemas.sdlc import OverviewOut
from app.services import artifacts as artifact_service
from app.services import planning, workflow, workitems
from app.services import projects as project_service


def overview(ctx: AuthContext, project_id: uuid.UUID) -> OverviewOut:
    project, _ = project_service.load(ctx, project_id)
    s = ctx.session
    final = workitems.final_status(project)
    base = (
        WorkItem.project_id == project_id,
        WorkItem.organization_id == ctx.org_id,
        WorkItem.deleted_at.is_(None),
    )
    by_status = dict(
        s.execute(
            select(WorkItem.status, func.count()).where(*base).group_by(WorkItem.status)
        ).all()
    )
    by_type = dict(
        s.execute(select(WorkItem.type, func.count()).where(*base).group_by(WorkItem.type)).all()
    )
    deliverable = WorkItem.type.in_(["story", "task", "bug", "subtask"])
    open_q = (*base, deliverable, WorkItem.status != final)
    open_items = s.scalar(select(func.count()).where(*open_q)) or 0
    done_items = (
        s.scalar(select(func.count()).where(*base, deliverable, WorkItem.status == final)) or 0
    )
    unassigned = s.scalar(select(func.count()).where(*open_q, WorkItem.assignee_id.is_(None))) or 0
    overdue = s.scalar(select(func.count()).where(*open_q, WorkItem.due_date < date.today())) or 0
    blocked = len(
        {
            i.id
            for i in workitems.build_out(
                s, project, s.scalars(select(WorkItem).where(*open_q)).all()
            )
            if i.blocked_by_open > 0
        }
    )
    workload_rows = s.execute(
        select(
            WorkItem.assignee_id,
            User.display_name,
            func.count(),
        )
        .join(User, User.id == WorkItem.assignee_id)
        .where(*base, deliverable, WorkItem.assignee_id.is_not(None))
        .group_by(WorkItem.assignee_id, User.display_name)
    ).all()
    open_by_user = dict(
        s.execute(
            select(WorkItem.assignee_id, func.count())
            .where(*open_q, WorkItem.assignee_id.is_not(None))
            .group_by(WorkItem.assignee_id)
        ).all()
    )
    workload = [
        {
            "user_id": str(uid),
            "name": name,
            "open": int(open_by_user.get(uid, 0)),
            "done": int(total) - int(open_by_user.get(uid, 0)),
        }
        for uid, name, total in workload_rows
    ]
    active = s.scalar(
        select(Sprint).where(Sprint.project_id == project_id, Sprint.status == "active")
    )
    sprint_info = None
    if active:
        sp = planning.sprint_out(ctx, project, [active])[0]
        sprint_info = sp.model_dump(mode="json")
    milestones = [
        m.model_dump(mode="json")
        for m in planning.list_milestones(ctx, project_id)
        if m.status == "open"
    ][:5]
    art_status = dict(
        s.execute(
            select(Artifact.status, func.count())
            .where(
                Artifact.project_id == project_id,
                Artifact.organization_id == ctx.org_id,
                Artifact.deleted_at.is_(None),
            )
            .group_by(Artifact.status)
        ).all()
    )
    wf = workflow.get_workflow(ctx, project_id)
    current = next((st for st in wf.stages if st.status == "active"), None)
    return OverviewOut(
        work_by_status={k: int(v) for k, v in by_status.items()},
        work_by_type={k: int(v) for k, v in by_type.items()},
        open_items=int(open_items),
        done_items=int(done_items),
        unassigned_open=int(unassigned),
        blocked_items=blocked,
        overdue_items=int(overdue),
        workload=workload,
        active_sprint=sprint_info,
        milestones=milestones,
        artifacts_by_status={k: int(v) for k, v in art_status.items()},
        pending_approvals=artifact_service.count_pending(ctx, project_id),
        current_stage=current.name if current else None,
        stage_ready=current.ready if current else False,
    )
