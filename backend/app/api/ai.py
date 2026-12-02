"""AI routes: providers, model registry, agents and runs."""

import uuid
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Query, Request, Response

from app.core.deps import Auth
from app.orchestration.runner import execute_run
from app.schemas.ai import (
    AgentOut,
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
from app.services import ai

router = APIRouter(tags=["ai"])
P = "/projects/{project_id}"


@router.get("/ai/providers", response_model=list[ProviderOut])
def providers(ctx: Auth) -> list[ProviderOut]:
    return ai.list_providers(ctx)


@router.get("/ai/models", response_model=list[ModelOut])
def models(ctx: Auth) -> list[ModelOut]:
    return ai.list_models(ctx)


@router.post("/ai/models", response_model=ModelOut, status_code=201)
def create_model(body: ModelCreate, ctx: Auth) -> ModelOut:
    return ai.create_model(ctx, body)


@router.patch("/ai/models/{model_id}", response_model=ModelOut)
def update_model(model_id: uuid.UUID, body: ModelUpdate, ctx: Auth) -> ModelOut:
    return ai.update_model(ctx, model_id, body)


@router.delete("/ai/models/{model_id}", status_code=204)
def delete_model(model_id: uuid.UUID, ctx: Auth) -> Response:
    ai.delete_model(ctx, model_id)
    return Response(status_code=204)


@router.get(f"{P}/agents", response_model=list[AgentOut])
def agents(project_id: uuid.UUID, ctx: Auth) -> list[AgentOut]:
    return ai.list_agents(ctx, project_id)


@router.post(f"{P}/agents/{{agent_key}}/runs", response_model=RunOut, status_code=202)
def start_run(
    project_id: uuid.UUID,
    agent_key: str,
    body: RunCreate,
    ctx: Auth,
    request: Request,
    background: BackgroundTasks,
) -> RunOut:
    run = ai.create_run(ctx, project_id, agent_key, body)
    # Runs after the response is sent, in a worker thread; clients poll the run for its status.
    background.add_task(execute_run, request.app.state.session_factory(), run.id)
    return run


@router.get(f"{P}/agent-runs", response_model=Page[RunOut])
def runs(
    project_id: uuid.UUID,
    ctx: Auth,
    agent: str | None = None,
    status: str | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> Page[RunOut]:
    return ai.list_runs(ctx, project_id, agent, status, page, page_size)


@router.get(f"{P}/agent-runs/{{run_id}}", response_model=RunOut)
def run(project_id: uuid.UUID, run_id: uuid.UUID, ctx: Auth) -> RunOut:
    return ai.get_run(ctx, project_id, run_id)


@router.post(f"{P}/agent-runs/{{run_id}}/cancel", response_model=RunOut)
def cancel(project_id: uuid.UUID, run_id: uuid.UUID, ctx: Auth) -> RunOut:
    return ai.cancel_run(ctx, project_id, run_id)


@router.get(f"{P}/artifacts/{{artifact_id}}/provenance", response_model=list[ProvenanceOut])
def provenance(project_id: uuid.UUID, artifact_id: uuid.UUID, ctx: Auth) -> list[ProvenanceOut]:
    return ai.provenance(ctx, project_id, artifact_id)


@router.get("/ai/model-versions", response_model=list[ModelVersionOut])
def model_versions(ctx: Auth) -> list[ModelVersionOut]:
    return ai.list_model_versions(ctx)


@router.post("/ai/model-versions", response_model=ModelVersionOut, status_code=201)
def create_model_version(body: ModelVersionCreate, ctx: Auth) -> ModelVersionOut:
    return ai.create_model_version(ctx, body)


@router.patch("/ai/model-versions/{version_id}", response_model=ModelVersionOut)
def update_model_version(
    version_id: uuid.UUID, body: ModelVersionUpdate, ctx: Auth
) -> ModelVersionOut:
    return ai.update_model_version(ctx, version_id, body)
