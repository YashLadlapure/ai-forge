import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel

ItemType = Literal["requirement", "epic", "story", "task", "subtask", "bug"]
Priority = Literal["low", "medium", "high", "critical"]
ReqKind = Literal["business", "functional", "non_functional"]


class WorkItemCreate(BaseModel):
    type: ItemType
    title: str = Field(min_length=2, max_length=300)
    description: str = Field(default="", max_length=20000)
    acceptance_criteria: str = Field(default="", max_length=20000)
    requirement_kind: ReqKind | None = None
    parent_id: uuid.UUID | None = None
    status: str | None = None
    priority: Priority = "medium"
    assignee_id: uuid.UUID | None = None
    story_points: int | None = Field(default=None, ge=0, le=1000)
    sprint_id: uuid.UUID | None = None
    milestone_id: uuid.UUID | None = None
    due_date: date | None = None
    labels: list[str] = Field(default_factory=list, max_length=20)


class WorkItemUpdate(BaseModel):
    """Only fields that are sent change. `row_version` is required (409 `stale_version`)."""

    row_version: int
    title: str | None = Field(default=None, min_length=2, max_length=300)
    description: str | None = Field(default=None, max_length=20000)
    acceptance_criteria: str | None = Field(default=None, max_length=20000)
    requirement_kind: ReqKind | None = None
    parent_id: uuid.UUID | None = None
    status: str | None = None
    priority: Priority | None = None
    assignee_id: uuid.UUID | None = None
    story_points: int | None = Field(default=None, ge=0, le=1000)
    sprint_id: uuid.UUID | None = None
    milestone_id: uuid.UUID | None = None
    due_date: date | None = None
    labels: list[str] | None = Field(default=None, max_length=20)
    # Fields in this set are cleared (set to null) even though null means "not sent" above.
    clear: list[
        Literal["parent_id", "assignee_id", "story_points", "sprint_id", "milestone_id", "due_date"]
    ] = Field(default_factory=list)


class WorkItemMove(BaseModel):
    status: str | None = None
    before_id: uuid.UUID | None = None  # place before this item; null = at the end


class WorkItemOut(ORMModel):
    id: uuid.UUID
    key: str
    number: int
    type: str
    title: str
    description: str
    acceptance_criteria: str
    requirement_kind: str | None
    parent_id: uuid.UUID | None
    parent_key: str | None
    status: str
    priority: str
    assignee_id: uuid.UUID | None
    assignee_name: str | None
    reporter_id: uuid.UUID
    reporter_name: str | None
    story_points: int | None
    sprint_id: uuid.UUID | None
    milestone_id: uuid.UUID | None
    due_date: date | None
    labels: list[str]
    rank: float
    row_version: int
    blocked_by_open: int  # number of unfinished items that block this one
    created_at: datetime
    updated_at: datetime


class LinkCreate(BaseModel):
    to_id: uuid.UUID
    kind: Literal["blocks", "relates", "implements"]


class LinkOut(BaseModel):
    id: uuid.UUID
    kind: str
    direction: Literal["outgoing", "incoming"]
    other_id: uuid.UUID
    other_key: str
    other_title: str
    other_status: str


class CommentCreate(BaseModel):
    body: str = Field(min_length=1, max_length=5000)


class CommentOut(BaseModel):
    id: uuid.UUID
    author_id: uuid.UUID
    author_name: str
    body: str
    created_at: datetime


class SprintCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    goal: str = Field(default="", max_length=2000)
    start_date: date | None = None
    end_date: date | None = None


class SprintUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    goal: str | None = Field(default=None, max_length=2000)
    start_date: date | None = None
    end_date: date | None = None


class SprintComplete(BaseModel):
    # Where unfinished items go: back to the backlog or into another planned sprint.
    move_unfinished_to: uuid.UUID | None = None


class SprintItems(BaseModel):
    item_ids: list[uuid.UUID] = Field(max_length=200)


class SprintOut(ORMModel):
    id: uuid.UUID
    name: str
    goal: str
    status: str
    start_date: date | None
    end_date: date | None
    item_count: int = 0
    done_count: int = 0
    points_total: int = 0
    points_done: int = 0


class MilestoneCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str = Field(default="", max_length=2000)
    due_date: date


class MilestoneUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    due_date: date | None = None
    status: Literal["open", "reached", "missed"] | None = None


class MilestoneOut(ORMModel):
    id: uuid.UUID
    name: str
    description: str
    due_date: date
    status: str
    is_overdue: bool = False
    item_count: int = 0
    done_count: int = 0


class BoardColumn(BaseModel):
    key: str
    name: str
    items: list[WorkItemOut]


class BoardOut(BaseModel):
    columns: list[BoardColumn]
    sprint_id: uuid.UUID | None
    sprint_name: str | None
    uses_sprints: bool
