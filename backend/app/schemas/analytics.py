import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

Environment = Literal["development", "staging", "production"]
DeployStatus = Literal["succeeded", "failed", "rolled_back"]


class DeploymentCreate(BaseModel):
    environment: Environment
    version: str = Field(min_length=1, max_length=80)
    status: DeployStatus
    git_ref: str = Field(default="", max_length=200)
    notes: str = Field(default="", max_length=4000)
    deployed_at: datetime | None = None  # defaults to now; may not be in the future


class DeploymentOut(BaseModel):
    id: uuid.UUID
    environment: str
    version: str
    status: str
    git_ref: str
    notes: str
    deployed_at: datetime
    created_by_name: str | None


class EnvironmentState(BaseModel):
    environment: str
    last_status: str | None
    last_version: str | None
    last_deployed_at: datetime | None
    last_good_version: str | None
    healthy: bool | None  # None when nothing was deployed


class DeploymentSummary(BaseModel):
    days: int
    total: int
    per_week: float
    failed: int
    change_failure_rate: float | None
    mean_time_to_restore_hours: float | None
    restores_measured: int
    environments: list[EnvironmentState]


class WeekPoint(BaseModel):
    week: date  # Monday
    created: int = 0
    completed: int = 0
    passed: int = 0
    failed: int = 0


class AgentUsage(BaseModel):
    agent_key: str
    runs: int
    succeeded: int
    failed: int
    approved: int
    rejected: int
    approval_rate: float | None  # approved / (approved + rejected); None until a decision exists


class SeverityCount(BaseModel):
    severity: str
    open: int


class MlStatus(BaseModel):
    kind: str
    examples: int
    available: bool
    reliable: bool
    model_error: float | None
    baseline_error: float | None
    reason: str


class ProjectAnalytics(BaseModel):
    weeks: list[WeekPoint]
    totals: dict[str, int]
    pass_rate: float | None
    agents: list[AgentUsage]
    security: list[SeverityCount] | None  # only for people who may manage security
    ml: list[MlStatus]
    deployments: DeploymentSummary


class OrgAnalytics(BaseModel):
    days: int
    projects_by_status: dict[str, int]
    projects_by_health: dict[str, int]
    weeks: list[WeekPoint]
    agent_runs: dict[str, int]
    test_executions: dict[str, int]
    pass_rate: float | None
    security_open: list[SeverityCount]
    security_projects_covered: int
    deployments: DeploymentSummary


class ModelStats(BaseModel):
    provider: str
    model: str
    calls: int
    ok: int
    errors: int
    invalid_output: int
    error_rate: float
    avg_latency_ms: float | None
    p95_latency_ms: float | None
    tokens_in: int
    tokens_out: int
    runs_succeeded: int
    approved: int
    rejected: int
    approval_rate: float | None


class VersionRow(BaseModel):
    name: str
    version: str
    base_model: str
    status: str
    eval_metrics: dict[str, object] | None


class ModelComparison(BaseModel):
    days: int
    models: list[ModelStats]
    versions: list[VersionRow]
    note: str
