import uuid
from typing import Literal

from pydantic import BaseModel


class CycleTime(BaseModel):
    completed_items: int
    median_days: float | None
    p85_days: float | None
    note: str


class SprintVelocity(BaseModel):
    sprint: str
    status: str
    items: int
    done_items: int
    points: int
    done_points: int


class RiskSignal(BaseModel):
    item_id: uuid.UUID
    key: str
    title: str
    status: str
    signals: list[str]


class ApprovalStats(BaseModel):
    pending: int
    decided: int
    median_decision_hours: float | None
    oldest_pending_days: float | None


class AgentStats(BaseModel):
    runs_30d: int
    succeeded: int
    failed: int
    scope: Literal["project", "own"]


class EngineeringMetrics(BaseModel):
    open_items: int
    done_items: int
    open_bugs: int
    total_bugs: int
    open_by_status: dict[str, int]
    cycle_time: CycleTime
    velocity: list[SprintVelocity]
    at_risk: list[RiskSignal]
    approvals: ApprovalStats
    agents: AgentStats
    artifacts_by_status: dict[str, int]


class ImpactNode(BaseModel):
    entity: Literal["work_item", "artifact"]
    id: uuid.UUID
    title: str
    key: str | None
    status: str
    relation: str
    depth: int
    needs_review: bool  # approved or finished work that depends on the changed item


class ImpactOut(BaseModel):
    root_title: str
    nodes: list[ImpactNode]
    note: str


class Neighbour(BaseModel):
    key: str
    title: str
    outcome: str
    similarity: float


class Prediction(BaseModel):
    kind: Literal["effort", "defect", "late"]
    available: bool
    reliable: bool
    value: float | None
    display: str
    metric: str
    model_error: float | None
    baseline_error: float | None
    examples: int
    reason: str
    neighbours: list[Neighbour]


class PredictionsOut(BaseModel):
    predictions: list[Prediction]
    method: str
