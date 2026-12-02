import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel

ArtifactType = Literal[
    "vision",
    "prd",
    "srs",
    "architecture",
    "design",
    "test_plan",
    "test_report",
    "risk_register",
    "release_plan",
    "retrospective",
    "code_proposal",
    "security_report",
    "documentation",
    "devops_plan",
    "health_report",
    "other",
]


class ReadinessItem(BaseModel):
    label: str
    met: bool
    detail: str = ""


class StageOut(BaseModel):
    id: uuid.UUID
    key: str
    name: str
    position: int
    status: str
    owner_roles: list[str]
    required_artifact_types: list[str]
    approval_required: bool
    readiness: list[ReadinessItem]
    ready: bool


class ColumnOut(BaseModel):
    key: str
    name: str


class WorkflowOut(BaseModel):
    methodology: str
    uses_sprints: bool
    columns: list[ColumnOut]
    stages: list[StageOut]
    can_manage: bool


class TransitionIn(BaseModel):
    action: Literal["start", "complete", "reopen"]
    note: str = Field(default="", max_length=1000)


class WorkflowEventOut(BaseModel):
    id: uuid.UUID
    stage_key: str
    stage_name: str
    actor_name: str
    from_status: str
    to_status: str
    note: str
    created_at: datetime


class ArtifactCreate(BaseModel):
    type: ArtifactType
    title: str = Field(min_length=2, max_length=200)
    stage_key: str | None = Field(default=None, max_length=40)
    content: str = Field(default="", max_length=200_000)


class ArtifactUpdate(BaseModel):
    row_version: int
    title: str | None = Field(default=None, min_length=2, max_length=200)
    stage_key: str | None = Field(default=None, max_length=40)


class RevisionCreate(BaseModel):
    # The version this edit started from. A different current version means someone else saved
    # first, so the edit is rejected (409 `stale_version`) instead of silently overwriting.
    base_version: int
    content: str = Field(max_length=200_000)
    change_note: str = Field(default="", max_length=300)


class ArtifactOut(BaseModel):
    id: uuid.UUID
    type: str
    title: str
    stage_key: str | None
    status: str
    owner_id: uuid.UUID
    owner_name: str
    current_version: int
    approved_version: int | None
    row_version: int
    updated_at: datetime
    created_at: datetime
    can_edit: bool = False
    content: str | None = None  # only on the detail endpoint


class VersionOut(BaseModel):
    number: int
    change_note: str
    author_name: str
    created_at: datetime
    content: str | None = None


class DiffOut(BaseModel):
    from_version: int
    to_version: int
    diff: str
    added: int
    removed: int


class RelationshipCreate(BaseModel):
    to_id: uuid.UUID
    kind: Literal["derived_from", "implements", "verifies", "relates"]


class RelationshipOut(BaseModel):
    id: uuid.UUID
    kind: str
    direction: Literal["outgoing", "incoming"]
    other_id: uuid.UUID
    other_title: str
    other_type: str
    other_status: str


class PermissionRule(BaseModel):
    subject_type: Literal["user", "role"]
    subject: str = Field(max_length=64)
    action: Literal["view", "edit"]
    effect: Literal["allow", "deny"]


class ApprovalOut(ORMModel):
    id: uuid.UUID
    project_id: uuid.UUID
    project_key: str
    artifact_id: uuid.UUID
    artifact_title: str
    artifact_type: str
    version_number: int
    status: str
    requested_by_name: str
    decided_by_name: str | None
    decided_at: datetime | None
    comments: str
    created_at: datetime
    is_current: bool


class DecisionIn(BaseModel):
    comments: str = Field(default="", max_length=2000)


class OverviewOut(BaseModel):
    work_by_status: dict[str, int]
    work_by_type: dict[str, int]
    open_items: int
    done_items: int
    unassigned_open: int
    blocked_items: int
    overdue_items: int
    workload: list[dict[str, object]]  # [{user_id, name, open, done}]
    active_sprint: dict[str, object] | None
    milestones: list[dict[str, object]]
    artifacts_by_status: dict[str, int]
    pending_approvals: int
    current_stage: str | None
    stage_ready: bool
