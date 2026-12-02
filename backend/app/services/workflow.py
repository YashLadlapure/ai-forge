"""Methodology workflow: stages, readiness checks, transitions and phase handoff."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import AuthContext
from app.core.errors import AppError, conflict, not_found
from app.core.permissions import Perm, project_permissions
from app.core.workflows import template_for
from app.models import (
    Artifact,
    Project,
    ProjectMember,
    User,
    WorkflowEvent,
    WorkflowStage,
)
from app.schemas.sdlc import (
    ColumnOut,
    ReadinessItem,
    StageOut,
    TransitionIn,
    WorkflowEventOut,
    WorkflowOut,
)
from app.services import projects as project_service
from app.services.governance import notify, record_activity

_PAST = {"start": "started", "complete": "completed", "reopen": "reopened"}


def ensure_stages(session: Session, project: Project) -> list[WorkflowStage]:
    """Copy the methodology template into the project (once). Safe to call repeatedly."""
    stages = list(
        session.scalars(
            select(WorkflowStage)
            .where(WorkflowStage.project_id == project.id)
            .order_by(WorkflowStage.position)
        )
    )
    if stages:
        return stages
    tpl = template_for(project.methodology)
    for pos, st in enumerate(tpl.stages):
        row = WorkflowStage(
            organization_id=project.organization_id,
            project_id=project.id,
            key=st.key,
            name=st.name,
            position=pos,
            status="active" if pos == 0 else "pending",
            exit_criteria={
                "artifact_types": list(st.artifact_types),
                "approval_required": st.approval_required,
            },
            owner_roles=list(st.owner_roles),
        )
        session.add(row)
        stages.append(row)
    session.flush()
    return stages


def _criteria(stage: WorkflowStage) -> tuple[list[str], bool]:
    crit = stage.exit_criteria or {}
    types = [str(t) for t in crit.get("artifact_types", [])]  # type: ignore[attr-defined]
    return types, bool(crit.get("approval_required", False))


def _readiness(
    stage: WorkflowStage, previous: WorkflowStage | None, artifacts: list[Artifact]
) -> list[ReadinessItem]:
    items: list[ReadinessItem] = []
    if previous is not None:
        items.append(
            ReadinessItem(
                label=f"Previous phase complete: {previous.name}",
                met=previous.status == "completed",
                detail=""
                if previous.status == "completed"
                else f"{previous.name} is {previous.status}",
            )
        )
    types, approval = _criteria(stage)
    for t in types:
        matching = [a for a in artifacts if a.type == t and a.status != "archived"]
        if approval:
            met = any(a.status == "approved" for a in matching)
            detail = "" if met else ("Waiting for approval" if matching else "No artifact yet")
            items.append(
                ReadinessItem(label=f"Approved {t.replace('_', ' ')}", met=met, detail=detail)
            )
        else:
            met = bool(matching)
            items.append(
                ReadinessItem(
                    label=f"{t.replace('_', ' ').capitalize()} artifact exists",
                    met=met,
                    detail="" if met else "No artifact yet",
                )
            )
    return items


def _stage_outs(session: Session, org_id: uuid.UUID, stages: list[WorkflowStage]) -> list[StageOut]:
    if not stages:
        return []
    artifacts = list(
        session.scalars(
            select(Artifact).where(
                Artifact.project_id == stages[0].project_id,
                Artifact.organization_id == org_id,
                Artifact.deleted_at.is_(None),
            )
        )
    )
    out = []
    for i, st in enumerate(stages):
        readiness = _readiness(st, stages[i - 1] if i > 0 else None, artifacts)
        types, approval = _criteria(st)
        out.append(
            StageOut(
                id=st.id,
                key=st.key,
                name=st.name,
                position=st.position,
                status=st.status,
                owner_roles=list(st.owner_roles),
                required_artifact_types=types,
                approval_required=approval,
                readiness=readiness,
                ready=all(r.met for r in readiness),
            )
        )
    return out


def get_workflow(ctx: AuthContext, project_id: uuid.UUID) -> WorkflowOut:
    project, member = project_service.load(ctx, project_id)
    had = bool(
        ctx.session.scalar(select(WorkflowStage.id).where(WorkflowStage.project_id == project_id))
    )
    stages = ensure_stages(ctx.session, project)
    if not had:  # projects created before Phase 3 get their stages on first view
        ctx.session.commit()
    tpl = template_for(project.methodology)
    return WorkflowOut(
        methodology=project.methodology,
        uses_sprints=tpl.uses_sprints,
        columns=[ColumnOut(key=c.key, name=c.name) for c in tpl.columns],
        stages=_stage_outs(ctx.session, ctx.org_id, stages),
        can_manage=Perm.WORKFLOW_MANAGE in project_permissions(member.roles),
    )


def transition(
    ctx: AuthContext, project_id: uuid.UUID, stage_id: uuid.UUID, body: TransitionIn
) -> WorkflowOut:
    project, _ = project_service.load(ctx, project_id, Perm.WORKFLOW_MANAGE)
    s = ctx.session
    stages = ensure_stages(s, project)
    idx = next((i for i, st in enumerate(stages) if st.id == stage_id), None)
    if idx is None:
        raise not_found("Workflow stage")
    stage = stages[idx]
    previous = stages[idx - 1] if idx > 0 else None
    nxt = stages[idx + 1] if idx + 1 < len(stages) else None
    old = stage.status

    if body.action == "start":
        if stage.status != "pending":
            raise conflict("Only a pending phase can be started", "invalid_transition")
        if previous is not None and previous.status != "completed":
            raise conflict(f"Complete {previous.name} first", "previous_incomplete")
        stage.status = "active"
    elif body.action == "complete":
        if stage.status != "active":
            raise conflict("Only the active phase can be completed", "invalid_transition")
        outs = _stage_outs(s, ctx.org_id, stages)
        unmet = [r for r in outs[idx].readiness if not r.met]
        if unmet:
            raise AppError(
                409,
                "not_ready",
                "This phase is not ready to complete",
                details=[{"label": r.label, "detail": r.detail} for r in unmet],
            )
        stage.status = "completed"
        if nxt is not None and nxt.status == "pending":
            nxt.status = "active"
            _handoff(ctx, project, stage, nxt)
    else:  # reopen
        if stage.status != "completed":
            raise conflict("Only a completed phase can be reopened", "invalid_transition")
        if nxt is not None and nxt.status == "completed":
            raise conflict(f"Reopen {nxt.name} first", "later_phase_completed")
        stage.status = "active"
        if nxt is not None and nxt.status == "active":
            nxt.status = "pending"
    s.add(
        WorkflowEvent(
            organization_id=ctx.org_id,
            project_id=project_id,
            stage_id=stage.id,
            actor_id=ctx.user.id,
            from_status=old,
            to_status=stage.status,
            note=body.note.strip(),
        )
    )
    record_activity(
        s,
        org_id=ctx.org_id,
        project_id=project_id,
        actor_id=ctx.user.id,
        verb=f"workflow.{body.action}",
        entity_type="workflow_stage",
        entity_id=stage.id,
        summary=f"{ctx.user.display_name} {_PAST[body.action]} phase {stage.name}",
    )
    s.commit()
    return get_workflow(ctx, project_id)


def _handoff(ctx: AuthContext, project: Project, done: WorkflowStage, nxt: WorkflowStage) -> None:
    """Tell the people who own the next phase that it is theirs now."""
    owners = set(nxt.owner_roles)
    rows = ctx.session.scalars(
        select(ProjectMember).where(
            ProjectMember.project_id == project.id, ProjectMember.organization_id == ctx.org_id
        )
    ).all()
    for m in rows:
        if m.user_id != ctx.user.id and owners & set(m.roles):
            notify(
                ctx.session,
                org_id=ctx.org_id,
                user_id=m.user_id,
                type_="workflow.handoff",
                title=f"{project.key}: {nxt.name} is ready for you",
                body=f"{done.name} was completed. Its approved artifacts are available in the workspace.",
                entity_type="workflow_stage",
                entity_id=nxt.id,
            )


def history(ctx: AuthContext, project_id: uuid.UUID) -> list[WorkflowEventOut]:
    project_service.load(ctx, project_id)
    rows = ctx.session.execute(
        select(WorkflowEvent, WorkflowStage, User.display_name)
        .join(WorkflowStage, WorkflowStage.id == WorkflowEvent.stage_id)
        .join(User, User.id == WorkflowEvent.actor_id)
        .where(WorkflowEvent.project_id == project_id, WorkflowEvent.organization_id == ctx.org_id)
        .order_by(WorkflowEvent.created_at.desc())
        .limit(200)
    ).all()
    return [
        WorkflowEventOut(
            id=e.id,
            stage_key=st.key,
            stage_name=st.name,
            actor_name=name,
            from_status=e.from_status,
            to_status=e.to_status,
            note=e.note,
            created_at=e.created_at,
        )
        for e, st, name in rows
    ]
