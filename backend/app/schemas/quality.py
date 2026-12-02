import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

Kind = Literal["functional", "edge", "negative", "security", "performance", "accessibility"]
Result = Literal["pass", "fail", "blocked", "skipped"]
Severity = Literal["info", "low", "medium", "high", "critical"]
FindingStatus = Literal["open", "triaged", "fixed", "accepted_risk", "false_positive"]


class TestCaseCreate(BaseModel):
    __test__ = False
    title: str = Field(min_length=2, max_length=200)
    kind: Kind = "functional"
    requirement_id: uuid.UUID | None = None
    preconditions: str = Field(default="", max_length=4000)
    steps: list[str] = Field(default_factory=list, max_length=30)
    expected: str = Field(default="", max_length=4000)


class TestCaseUpdate(BaseModel):
    __test__ = False
    title: str | None = Field(default=None, min_length=2, max_length=200)
    kind: Kind | None = None
    requirement_id: uuid.UUID | None = None
    preconditions: str | None = Field(default=None, max_length=4000)
    steps: list[str] | None = Field(default=None, max_length=30)
    expected: str | None = Field(default=None, max_length=4000)
    status: Literal["active", "retired"] | None = None
    clear_requirement: bool = False


class TestCaseOut(BaseModel):
    __test__ = False
    id: uuid.UUID
    title: str
    kind: str
    requirement_id: uuid.UUID | None
    requirement_key: str | None
    preconditions: str
    steps: list[str]
    expected: str
    status: str
    source: str
    latest_result: str
    last_executed_at: datetime | None
    created_at: datetime


class ImportIn(BaseModel):
    run_id: uuid.UUID


class ExecutionIn(BaseModel):
    result: Result
    notes: str = Field(default="", max_length=4000)
    build_ref: str = Field(default="", max_length=120)
    create_bug: bool = False


class ExecutionOut(BaseModel):
    id: uuid.UUID
    result: str
    notes: str
    build_ref: str
    bug_id: uuid.UUID | None
    executed_by_name: str | None
    created_at: datetime


class Uncovered(BaseModel):
    id: uuid.UUID
    key: str
    title: str


class SecuritySummary(BaseModel):
    open_by_severity: dict[str, int]
    open_total: int


class QualitySummary(BaseModel):
    requirements: int
    covered_requirements: int
    uncovered: list[Uncovered]
    active_cases: int
    by_result: dict[str, int]  # pass, fail, blocked, skipped, not_run
    pass_rate: float | None  # of executed cases; None when nothing has been run
    open_bugs: int
    failing_ci_links: int
    security: SecuritySummary | None  # only for people allowed to manage security


class FindingOut(BaseModel):
    id: uuid.UUID
    source: str
    severity: str
    title: str
    location: str
    detail: str
    status: str
    status_note: str
    created_at: datetime
    updated_at: datetime


class FindingUpdate(BaseModel):
    status: FindingStatus
    note: str = Field(default="", max_length=2000)


class DependencyScanIn(BaseModel):
    filename: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=200_000)


class ScanResult(BaseModel):
    scanned: int  # artifacts and items, or dependencies
    new: int
    reopened: int
    existing: int
    skipped: int = 0
    note: str = ""
