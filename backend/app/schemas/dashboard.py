import uuid
from datetime import date, datetime

from pydantic import BaseModel


class Counts(BaseModel):
    total: int
    active: int
    completed: int
    delayed: int
    at_risk: int


class ProjectRow(BaseModel):
    id: uuid.UUID
    key: str
    name: str
    status: str
    health: str
    methodology: str
    target_date: date | None
    is_delayed: bool


class ActivityOut(BaseModel):
    id: uuid.UUID
    project_id: uuid.UUID | None
    actor_name: str | None
    verb: str
    summary: str
    created_at: datetime


class UnavailableWidget(BaseModel):
    widget: str
    reason: str


class DashboardOut(BaseModel):
    counts: Counts
    projects: list[ProjectRow]
    recent_activity: list[ActivityOut]
    unread_notifications: int
    # Widgets whose data sources do not exist yet. Shown explicitly instead of fabricated numbers.
    unavailable: list[UnavailableWidget]


class NotificationOut(BaseModel):
    id: uuid.UUID
    type: str
    title: str
    body: str
    entity_type: str | None
    entity_id: str | None
    read: bool
    created_at: datetime


class AuditOut(BaseModel):
    id: uuid.UUID
    actor_id: uuid.UUID | None
    actor_name: str | None
    action: str
    entity_type: str
    entity_id: str | None
    ip: str | None
    request_id: str | None
    created_at: datetime
