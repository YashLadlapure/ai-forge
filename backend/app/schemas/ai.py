import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel

Provider = Literal["openai", "ollama", "custom", "demo"]


class ProviderOut(BaseModel):
    name: str
    configured: bool
    available: bool
    detail: str
    models: list[str]


class ModelCreate(BaseModel):
    provider: Provider
    model: str = Field(min_length=1, max_length=120)
    label: str = Field(min_length=1, max_length=120)
    temperature: float = Field(default=0.2, ge=0, le=1)
    is_default: bool = False


class ModelUpdate(BaseModel):
    label: str | None = Field(default=None, min_length=1, max_length=120)
    enabled: bool | None = None
    is_default: bool | None = None
    temperature: float | None = Field(default=None, ge=0, le=1)


class ModelOut(ORMModel):
    id: uuid.UUID
    provider: str
    model: str
    label: str
    enabled: bool
    is_default: bool
    temperature: float


class AgentOut(BaseModel):
    key: str
    name: str
    description: str
    artifact_type: str
    input_types: list[str]
    allowed_roles: list[str]
    can_run: bool


class RunCreate(BaseModel):
    task: str = Field(min_length=3, max_length=8000)
    input_artifact_ids: list[uuid.UUID] = Field(default_factory=list, max_length=10)
    target_artifact_id: uuid.UUID | None = None
    feedback: str = Field(default="", max_length=4000)
    model_id: uuid.UUID | None = None
    stage_key: str | None = Field(default=None, max_length=40)
    title: str | None = Field(default=None, min_length=2, max_length=200)
    submit_for_approval: bool = True
    use_project_memory: bool = True


class ModelCallOut(ORMModel):
    provider: str
    model: str
    status: str
    error: str | None
    tokens_in: int | None
    tokens_out: int | None
    latency_ms: int
    created_at: datetime


class RunOut(BaseModel):
    id: uuid.UUID
    agent_key: str
    agent_name: str
    status: str
    task: str
    feedback: str
    requested_by: uuid.UUID
    requested_by_name: str
    input_artifact_ids: list[str]
    target_artifact_id: uuid.UUID | None
    error: str | None
    provider: str | None
    model: str | None
    prompt_version: str | None
    tokens_in: int | None
    tokens_out: int | None
    latency_ms: int | None
    result_artifact_id: uuid.UUID | None
    result_version: int | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    use_memory: bool = False
    # Detail only
    context_refs: list[dict[str, object]] | None = None
    output: dict[str, object] | None = None
    calls: list[ModelCallOut] | None = None


class ProvenanceOut(BaseModel):
    run_id: uuid.UUID
    agent_name: str
    version_number: int | None
    provider: str | None
    model: str | None
    prompt_version: str | None
    requested_by_name: str
    created_at: datetime


class ModelVersionCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    version: str = Field(min_length=1, max_length=40)
    base_model: str = Field(min_length=2, max_length=200)
    license: str = Field(min_length=2, max_length=120)
    training_config: dict[str, object] = Field(default_factory=dict)
    dataset_card: dict[str, object] = Field(default_factory=dict)
    artifact_uri: str = Field(default="", max_length=500)
    notes: str = Field(default="", max_length=4000)


class ModelVersionUpdate(BaseModel):
    status: Literal["registered", "candidate", "promoted", "retired"] | None = None
    eval_metrics: dict[str, object] | None = None
    artifact_uri: str | None = Field(default=None, max_length=500)
    notes: str | None = Field(default=None, max_length=4000)


class ModelVersionOut(ORMModel):
    id: uuid.UUID
    name: str
    version: str
    base_model: str
    license: str
    status: str
    training_config: dict[str, object]
    dataset_card: dict[str, object]
    eval_metrics: dict[str, object] | None
    artifact_uri: str
    notes: str
    created_at: datetime
