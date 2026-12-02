"""AI service: model registry, agent catalogue, run requests, history and provenance."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agents.registry import AgentDefinition, all_agents, get_agent
from app.core.deps import AuthContext
from app.core.errors import bad_request, conflict, forbidden, not_found
from app.core.permissions import Perm
from app.models import AgentRun, ModelCall, ModelConfig, ModelVersion, User, WorkflowStage
from app.models.base import utcnow
from app.orchestration.providers import ProviderStatus
from app.orchestration.runner import get_router
from app.schemas.ai import (
    AgentOut,
    ModelCallOut,
    ModelCreate,
    ModelOut,
    ModelUpdate,
    ModelVersionCreate,
    ModelVersionOut,
    ModelVersionUpdate,
    ProvenanceOut,
    ProviderOut,
    RunCreate,
    RunOut,
)
from app.schemas.common import Page
from app.services import artifacts
from app.services.governance import record_activity, record_audit

# ---- providers and model registry --------------------------------------------------------------


def provider_statuses() -> list[ProviderStatus]:
    return [p.status() for p in get_router().providers.values()]


def list_providers(ctx: AuthContext) -> list[ProviderOut]:
    return [
        ProviderOut(
            name=p.name,
            configured=p.configured,
            available=p.available,
            detail=p.detail,
            models=p.models,
        )
        for p in provider_statuses()
    ]


def list_models(ctx: AuthContext) -> list[ModelOut]:
    rows = ctx.session.scalars(
        select(ModelConfig)
        .where(ModelConfig.organization_id == ctx.org_id)
        .order_by(ModelConfig.label)
    ).all()
    return [ModelOut.model_validate(m) for m in rows]


def _require_admin(ctx: AuthContext) -> None:
    if Perm.ORG_MANAGE_MEMBERS not in ctx.perms:
        raise forbidden()


def _model(ctx: AuthContext, model_id: uuid.UUID) -> ModelConfig:
    m = ctx.session.scalar(
        select(ModelConfig).where(
            ModelConfig.id == model_id, ModelConfig.organization_id == ctx.org_id
        )
    )
    if m is None:
        raise not_found("Model")
    return m


def _make_default(ctx: AuthContext, keep: ModelConfig) -> None:
    for other in ctx.session.scalars(
        select(ModelConfig).where(
            ModelConfig.organization_id == ctx.org_id, ModelConfig.id != keep.id
        )
    ):
        other.is_default = False
    keep.is_default = True


def create_model(ctx: AuthContext, body: ModelCreate) -> ModelOut:
    _require_admin(ctx)
    s = ctx.session
    if body.provider not in get_router().providers:
        raise bad_request(
            "That provider is not available in this environment", "provider_unavailable"
        )
    exists = s.scalar(
        select(ModelConfig.id).where(
            ModelConfig.organization_id == ctx.org_id,
            ModelConfig.provider == body.provider,
            ModelConfig.model == body.model.strip(),
        )
    )
    if exists:
        raise conflict("This model is already registered", "model_exists")
    first = (
        s.scalar(
            select(func.count())
            .select_from(ModelConfig)
            .where(ModelConfig.organization_id == ctx.org_id)
        )
        == 0
    )
    m = ModelConfig(
        organization_id=ctx.org_id,
        provider=body.provider,
        model=body.model.strip(),
        label=body.label.strip(),
        temperature=body.temperature,
    )
    s.add(m)
    s.flush()
    if body.is_default or first:
        _make_default(ctx, m)
    record_audit(
        s,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action="ai.model_registered",
        entity_type="model_config",
        entity_id=m.id,
        after={"provider": m.provider, "model": m.model},
    )
    s.commit()
    return ModelOut.model_validate(m)


def update_model(ctx: AuthContext, model_id: uuid.UUID, body: ModelUpdate) -> ModelOut:
    _require_admin(ctx)
    m = _model(ctx, model_id)
    data = body.model_dump(exclude_unset=True)
    if "label" in data and data["label"]:
        m.label = data["label"].strip()
    if data.get("temperature") is not None:
        m.temperature = data["temperature"]
    if data.get("enabled") is not None:
        m.enabled = data["enabled"]
        if not m.enabled:
            m.is_default = False
    if data.get("is_default"):
        if not m.enabled:
            raise bad_request("Enable the model before making it the default", "model_disabled")
        _make_default(ctx, m)
    record_audit(
        ctx.session,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action="ai.model_updated",
        entity_type="model_config",
        entity_id=m.id,
        after=data,
    )
    ctx.session.commit()
    return ModelOut.model_validate(m)


def delete_model(ctx: AuthContext, model_id: uuid.UUID) -> None:
    _require_admin(ctx)
    m = _model(ctx, model_id)
    record_audit(
        ctx.session,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action="ai.model_removed",
        entity_type="model_config",
        entity_id=m.id,
        before={"provider": m.provider, "model": m.model},
    )
    ctx.session.delete(m)
    ctx.session.commit()


# ---- agents ------------------------------------------------------------------------------------


def _can_run(agent: AgentDefinition, roles: set[str], perms: frozenset[Perm]) -> bool:
    if Perm.ARTIFACT_EDIT not in perms:
        return False
    return Perm.ARTIFACT_APPROVE in perms or bool(agent.allowed_roles & roles)


def list_agents(ctx: AuthContext, project_id: uuid.UUID) -> list[AgentOut]:
    a = artifacts._access(ctx, project_id)
    return [
        AgentOut(
            key=ag.key,
            name=ag.name,
            description=ag.description,
            artifact_type=ag.artifact_type,
            input_types=list(ag.input_types),
            allowed_roles=sorted(ag.allowed_roles | {"project_manager"}),
            can_run=_can_run(ag, a.roles, a.perms),
        )
        for ag in all_agents()
    ]


# ---- runs --------------------------------------------------------------------------------------


def _out(ctx: AuthContext, runs: list[AgentRun], detail: bool = False) -> list[RunOut]:
    names = (
        {
            u.id: u.display_name
            for u in ctx.session.scalars(
                select(User).where(User.id.in_({r.requested_by for r in runs}))
            )
        }
        if runs
        else {}
    )
    calls: dict[uuid.UUID, list[ModelCall]] = {}
    if detail and runs:
        for c in ctx.session.scalars(
            select(ModelCall)
            .where(ModelCall.run_id.in_([r.id for r in runs]))
            .order_by(ModelCall.created_at)
        ):
            calls.setdefault(c.run_id, []).append(c)
    out = []
    for r in runs:
        ag = get_agent(r.agent_key)
        out.append(
            RunOut(
                id=r.id,
                agent_key=r.agent_key,
                agent_name=ag.name if ag else r.agent_key,
                status=r.status,
                task=r.task,
                feedback=r.feedback,
                requested_by=r.requested_by,
                requested_by_name=names.get(r.requested_by, "Unknown"),
                input_artifact_ids=list(r.input_artifact_ids),
                target_artifact_id=r.target_artifact_id,
                error=r.error,
                provider=r.provider,
                model=r.model,
                prompt_version=r.prompt_version,
                tokens_in=r.tokens_in,
                tokens_out=r.tokens_out,
                latency_ms=r.latency_ms,
                result_artifact_id=r.result_artifact_id,
                result_version=r.result_version,
                created_at=r.created_at,
                started_at=r.started_at,
                finished_at=r.finished_at,
                use_memory=r.use_memory,
                context_refs=r.context_refs if detail else None,
                output=r.output if detail else None,
                calls=[ModelCallOut.model_validate(c) for c in calls.get(r.id, [])]
                if detail
                else None,
            )
        )
    return out


def create_run(ctx: AuthContext, project_id: uuid.UUID, agent_key: str, body: RunCreate) -> RunOut:
    a = artifacts._access(ctx, project_id)
    agent = get_agent(agent_key)
    if agent is None:
        raise not_found("Agent")
    if not _can_run(agent, a.roles, a.perms):
        raise forbidden()
    s = ctx.session
    if (
        body.stage_key
        and s.scalar(
            select(WorkflowStage.id).where(
                WorkflowStage.project_id == project_id, WorkflowStage.key == body.stage_key
            )
        )
        is None
    ):
        raise bad_request("Unknown workflow phase", "invalid_stage")
    # The agent may only read what the requester can read: a hidden artifact looks like a missing one.
    for aid in set(body.input_artifact_ids):
        artifacts.get(ctx, project_id, aid)
    if body.target_artifact_id:
        t = artifacts.get(ctx, project_id, body.target_artifact_id)
        if t.type != agent.artifact_type:
            raise bad_request(
                f"{agent.name} produces {agent.artifact_type} artifacts", "wrong_target_type"
            )
        if not t.can_edit:
            raise forbidden()
        if t.status in ("in_review", "archived"):
            raise conflict(
                "That artifact is in review or archived and cannot be revised", "invalid_state"
            )
    if body.model_id:
        m = _model(ctx, body.model_id)
        if not m.enabled:
            raise bad_request("That model is disabled", "model_disabled")
    run = AgentRun(
        organization_id=ctx.org_id,
        project_id=project_id,
        agent_key=agent.key,
        requested_by=ctx.user.id,
        task=body.task.strip(),
        feedback=body.feedback.strip(),
        input_artifact_ids=[str(i) for i in dict.fromkeys(body.input_artifact_ids)],
        target_artifact_id=body.target_artifact_id,
        stage_key=body.stage_key,
        title=body.title,
        requested_model_id=body.model_id,
        submit_for_approval=body.submit_for_approval,
        use_memory=body.use_project_memory,
    )
    s.add(run)
    s.flush()
    record_audit(
        s,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action="agent.run_requested",
        entity_type="agent_run",
        entity_id=run.id,
        after={"agent": agent.key, "project_id": str(project_id)},
    )
    record_activity(
        s,
        org_id=ctx.org_id,
        project_id=project_id,
        actor_id=ctx.user.id,
        verb="agent.requested",
        entity_type="agent_run",
        entity_id=run.id,
        summary=f"{ctx.user.display_name} asked the {agent.name}",
    )
    s.commit()
    return _out(ctx, [run])[0]


def _visible_run(ctx: AuthContext, project_id: uuid.UUID, run_id: uuid.UUID) -> AgentRun:
    a = artifacts._access(ctx, project_id)
    run = ctx.session.scalar(
        select(AgentRun).where(
            AgentRun.id == run_id,
            AgentRun.project_id == project_id,
            AgentRun.organization_id == ctx.org_id,
        )
    )
    # Run inputs and outputs can contain material the other members may not see: only the
    # requester and project managers can open a run.
    if run is None or not (a.is_pm or run.requested_by == ctx.user.id):
        raise not_found("Agent run")
    return run


def get_run(ctx: AuthContext, project_id: uuid.UUID, run_id: uuid.UUID) -> RunOut:
    return _out(ctx, [_visible_run(ctx, project_id, run_id)], detail=True)[0]


def list_runs(
    ctx: AuthContext,
    project_id: uuid.UUID,
    agent_key: str | None,
    status: str | None,
    page: int,
    page_size: int,
) -> Page[RunOut]:
    a = artifacts._access(ctx, project_id)
    conds = [AgentRun.project_id == project_id, AgentRun.organization_id == ctx.org_id]
    if not a.is_pm:
        conds.append(AgentRun.requested_by == ctx.user.id)
    if agent_key:
        conds.append(AgentRun.agent_key == agent_key)
    if status:
        conds.append(AgentRun.status == status)
    s = ctx.session
    total = s.scalar(select(func.count()).select_from(AgentRun).where(*conds)) or 0
    rows = s.scalars(
        select(AgentRun)
        .where(*conds)
        .order_by(AgentRun.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return Page(items=_out(ctx, list(rows)), page=page, page_size=page_size, total=total)


def cancel_run(ctx: AuthContext, project_id: uuid.UUID, run_id: uuid.UUID) -> RunOut:
    run = _visible_run(ctx, project_id, run_id)
    if run.status not in ("queued", "running"):
        raise conflict("Only a queued or running run can be cancelled", "invalid_state")
    run.status = "cancelled"
    run.finished_at = utcnow()
    ctx.session.commit()
    return _out(ctx, [run])[0]


def provenance(
    ctx: AuthContext, project_id: uuid.UUID, artifact_id: uuid.UUID
) -> list[ProvenanceOut]:
    """Which model runs produced versions of this artifact. Requires view access to the artifact."""
    artifacts.get(ctx, project_id, artifact_id)
    runs = ctx.session.scalars(
        select(AgentRun)
        .where(AgentRun.result_artifact_id == artifact_id, AgentRun.organization_id == ctx.org_id)
        .order_by(AgentRun.created_at.desc())
    ).all()
    names = (
        {
            u.id: u.display_name
            for u in ctx.session.scalars(
                select(User).where(User.id.in_({r.requested_by for r in runs}))
            )
        }
        if runs
        else {}
    )
    out = []
    for r in runs:
        ag = get_agent(r.agent_key)
        out.append(
            ProvenanceOut(
                run_id=r.id,
                agent_name=ag.name if ag else r.agent_key,
                version_number=r.result_version,
                provider=r.provider,
                model=r.model,
                prompt_version=r.prompt_version,
                requested_by_name=names.get(r.requested_by, "Unknown"),
                created_at=r.created_at,
            )
        )
    return out


def fail_interrupted(session: Session) -> int:
    """At startup, runs left queued/running by a stopped process can never finish: mark them failed."""
    rows = session.scalars(select(AgentRun).where(AgentRun.status.in_(["queued", "running"]))).all()
    for r in rows:
        r.status = "failed"
        r.error = "Interrupted because the server restarted. Run it again."
        r.finished_at = utcnow()
    session.commit()
    return len(rows)


# ---- fine-tuned model versions ---------------------------------------------------------------


def list_model_versions(ctx: AuthContext) -> list[ModelVersionOut]:
    rows = ctx.session.scalars(
        select(ModelVersion)
        .where(ModelVersion.organization_id == ctx.org_id)
        .order_by(ModelVersion.created_at.desc())
    ).all()
    return [ModelVersionOut.model_validate(r) for r in rows]


def create_model_version(ctx: AuthContext, body: ModelVersionCreate) -> ModelVersionOut:
    _require_admin(ctx)
    s = ctx.session
    if s.scalar(
        select(ModelVersion.id).where(
            ModelVersion.organization_id == ctx.org_id,
            ModelVersion.name == body.name.strip(),
            ModelVersion.version == body.version.strip(),
        )
    ):
        raise conflict("This model version is already registered", "version_exists")
    row = ModelVersion(
        organization_id=ctx.org_id,
        name=body.name.strip(),
        version=body.version.strip(),
        base_model=body.base_model.strip(),
        license=body.license.strip(),
        training_config=body.training_config,
        dataset_card=body.dataset_card,
        artifact_uri=body.artifact_uri.strip(),
        notes=body.notes,
        created_by=ctx.user.id,
    )
    s.add(row)
    s.flush()
    record_audit(
        s,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action="ai.model_version_registered",
        entity_type="model_version",
        entity_id=row.id,
        after={"name": row.name, "version": row.version, "base_model": row.base_model},
    )
    s.commit()
    return ModelVersionOut.model_validate(row)


def update_model_version(
    ctx: AuthContext, version_id: uuid.UUID, body: ModelVersionUpdate
) -> ModelVersionOut:
    _require_admin(ctx)
    row = ctx.session.scalar(
        select(ModelVersion).where(
            ModelVersion.id == version_id, ModelVersion.organization_id == ctx.org_id
        )
    )
    if row is None:
        raise not_found("Model version")
    data = body.model_dump(exclude_unset=True)
    if data.get("eval_metrics") is not None:
        row.eval_metrics = data["eval_metrics"]
    if data.get("artifact_uri") is not None:
        row.artifact_uri = data["artifact_uri"].strip()
    if data.get("notes") is not None:
        row.notes = data["notes"]
    if data.get("status"):
        # A model is promoted on the strength of a recorded evaluation, never on a claim.
        if data["status"] in ("candidate", "promoted") and not row.eval_metrics:
            raise bad_request(
                "Record evaluation results before marking this version a candidate or promoting it",
                "evaluation_required",
            )
        row.status = data["status"]
    record_audit(
        ctx.session,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action="ai.model_version_updated",
        entity_type="model_version",
        entity_id=row.id,
        after={k: v for k, v in data.items() if k != "eval_metrics"},
    )
    ctx.session.commit()
    return ModelVersionOut.model_validate(row)
