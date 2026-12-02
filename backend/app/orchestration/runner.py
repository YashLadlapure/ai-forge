"""Executes one agent run in a worker thread: gather inputs, call the router, validate, draft, submit."""

import json
import logging
import re
import uuid
from collections.abc import Callable
from functools import lru_cache

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.agents.registry import AgentDefinition, get_agent
from app.core.config import get_settings
from app.core.deps import AuthContext
from app.core.errors import AppError
from app.models import AgentRun, ArtifactVersion, ModelCall, ModelConfig, OrganizationMember, User
from app.models.base import utcnow
from app.orchestration.providers import build_providers
from app.orchestration.router import ModelRouter, RoutingError
from app.schemas.rag import HitOut
from app.schemas.sdlc import ArtifactCreate, RevisionCreate
from app.services import artifacts, rag
from app.services.governance import notify, record_activity

log = logging.getLogger("aiforge.agents")


@lru_cache
def get_router() -> ModelRouter:
    s = get_settings()
    return ModelRouter(build_providers(s), s)


_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$")


def _parser(agent: AgentDefinition) -> Callable[[str], object]:
    def parse(text: str) -> object:
        return agent.output_model.model_validate_json(_FENCE.sub("", text.strip()))

    return parse


def _build_prompt(
    run: AgentRun,
    inputs: list[tuple[str, str]],
    target: tuple[str, str] | None,
    memory: list[HitOut],
    facts: str = "",
) -> str:
    budget = get_settings().ai_max_context_chars
    parts = [f"Task:\n{run.task.strip()}"]
    if run.feedback.strip():
        parts.append(f"Reviewer feedback to address:\n{run.feedback.strip()}")
    if target:
        parts.append(
            f"Current draft to improve (title: {target[0]}):\n<data>\n{target[1][:budget]}\n</data>"
        )
        budget -= min(budget, len(target[1]))
    for title, content in inputs:
        chunk = content[: max(budget, 0)]
        budget -= len(chunk)
        parts.append(f"Project material (title: {title}):\n<data>\n{chunk}\n</data>")
    if facts:
        parts.append(
            f"Metrics computed by the platform from project records:\n<data>\n{facts}\n</data>"
        )
    for h in memory:
        where = f"{h.artifact_title} v{h.version}" + (f" > {h.heading}" if h.heading else "")
        parts.append(f"Approved project memory (source: {where}):\n<data>\n{h.text}\n</data>")
    return "\n\n".join(parts)


def _fail(s: Session, run: AgentRun, message: str) -> None:
    s.rollback()
    run.status = "failed"
    run.error = message[:1000]
    run.finished_at = utcnow()
    notify(
        s,
        org_id=run.organization_id,
        user_id=run.requested_by,
        type_="agent.failed",
        title="An agent run failed",
        body=message[:300],
        entity_type="agent_run",
        entity_id=run.id,
    )
    s.commit()


def execute_run(factory: sessionmaker[Session], run_id: uuid.UUID) -> None:
    with factory() as s:
        try:
            _execute(s, run_id)
        except Exception:  # noqa: BLE001 - a run must always end in a recorded state
            log.exception("agent run crashed", extra={"run_id": str(run_id)})
            s.rollback()
            run = s.get(AgentRun, run_id)
            if run is not None and run.status in ("queued", "running"):
                _fail(s, run, "The run stopped because of an internal error.")


def _execute(s: Session, run_id: uuid.UUID) -> None:
    run = s.get(AgentRun, run_id)
    if run is None or run.status != "queued":
        return
    run.status = "running"
    run.started_at = utcnow()
    s.commit()

    agent = get_agent(run.agent_key)
    user = s.get(User, run.requested_by)
    member = s.scalar(
        select(OrganizationMember).where(
            OrganizationMember.user_id == run.requested_by,
            OrganizationMember.organization_id == run.organization_id,
        )
    )
    if agent is None or user is None or not user.is_active or member is None:
        return _fail(s, run, "The agent or the requesting user is no longer available.")
    # The run acts with the requester's own permissions, exactly as if they did it by hand.
    ctx = AuthContext(user=user, org_id=run.organization_id, org_role=member.org_role, session=s)
    pid = run.project_id

    try:
        inputs = []
        for aid in run.input_artifact_ids:
            a = artifacts.get(ctx, pid, uuid.UUID(aid))
            inputs.append((a.title, a.content or ""))
        target = None
        base_version = 0
        if run.target_artifact_id:
            t = artifacts.get(ctx, pid, run.target_artifact_id)
            target = (t.title, t.content or "")
            base_version = t.current_version
    except AppError as exc:
        return _fail(s, run, f"Could not read the input artifacts: {exc.message}")

    memory: list[HitOut] = []
    if run.use_memory:
        try:
            skip = {uuid.UUID(i) for i in run.input_artifact_ids} | {run.target_artifact_id}
            memory = [h for h in rag.search(ctx, pid, run.task, k=5) if h.artifact_id not in skip]
        except Exception:  # noqa: BLE001 - memory is a help, never a reason to fail the run
            s.rollback()
            log.warning("project memory unavailable for run", extra={"run_id": str(run.id)})
        run.context_refs = [
            {
                "artifact_id": str(h.artifact_id),
                "title": h.artifact_title,
                "version": h.version,
                "heading": h.heading,
                "score": h.score,
            }
            for h in memory
        ]
        s.commit()

    facts = ""
    if agent.context is not None:
        try:
            facts = agent.context(ctx, pid)
        except AppError as exc:
            return _fail(s, run, f"Could not compute project metrics: {exc.message}")

    router = get_router()
    models = list(
        s.scalars(select(ModelConfig).where(ModelConfig.organization_id == run.organization_id))
    )
    preferred = next((m for m in models if m.id == run.requested_model_id), None)
    schema = agent.output_model.model_json_schema()
    try:
        routed = router.generate(
            s,
            run,
            router.candidates(models, preferred),
            agent.system_prompt,
            _build_prompt(run, inputs, target, memory, facts),
            schema,
            _parser(agent),
        )
    except RoutingError as exc:
        return _fail(s, run, str(exc))

    s.refresh(run)
    if run.status == "cancelled":  # the user cancelled while the model was working
        return
    output = routed.value
    totals = s.execute(
        select(
            func.sum(ModelCall.tokens_in),
            func.sum(ModelCall.tokens_out),
            func.sum(ModelCall.latency_ms),
        ).where(ModelCall.run_id == run.id)
    ).one()
    run.output = json.loads(output.model_dump_json())  # type: ignore[attr-defined]
    run.provider, run.model, run.prompt_version = (
        routed.model.provider,
        routed.model.model,
        agent.prompt_version,
    )
    run.tokens_in, run.tokens_out, run.latency_ms = (
        int(x) if x is not None else None for x in totals
    )
    s.commit()  # keep the validated output even if drafting the artifact fails below

    content = agent.render(output)  # type: ignore[arg-type]
    note = f"Drafted by {agent.name} ({routed.model.provider}/{routed.model.model})"[:300]
    try:
        if run.target_artifact_id:
            art = artifacts.revise(
                ctx,
                pid,
                run.target_artifact_id,
                RevisionCreate(base_version=base_version, content=content, change_note=note),
            )
            version = art.current_version
        else:
            art = artifacts.create(
                ctx,
                pid,
                ArtifactCreate(
                    type=agent.artifact_type,
                    title=run.title or agent.default_title,
                    stage_key=run.stage_key,
                    content=content,
                ),
            )
            version = 1
            v = s.scalar(
                select(ArtifactVersion).where(
                    ArtifactVersion.artifact_id == art.id, ArtifactVersion.number == 1
                )
            )
            if v is not None:
                v.change_note = note
        run.result_artifact_id, run.result_version = art.id, version
        s.commit()
        if run.submit_for_approval:
            artifacts.submit(ctx, pid, art.id)
    except AppError as exc:
        return _fail(
            s, run, f"The output is valid but could not be saved as a draft: {exc.message}"
        )

    run.status = "succeeded"
    run.finished_at = utcnow()
    record_activity(
        s,
        org_id=run.organization_id,
        project_id=pid,
        actor_id=run.requested_by,
        verb="agent.completed",
        entity_type="agent_run",
        entity_id=run.id,
        summary=f"{agent.name} drafted '{art.title}'"
        + (" and sent it for approval" if run.submit_for_approval else ""),
    )
    notify(
        s,
        org_id=run.organization_id,
        user_id=run.requested_by,
        type_="agent.completed",
        title=f"{agent.name} finished",
        body=f"'{art.title}' is ready for review",
        entity_type="artifact",
        entity_id=art.id,
    )
    s.commit()
