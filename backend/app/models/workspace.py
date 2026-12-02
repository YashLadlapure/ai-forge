"""Planning tables: work items, links, comments, sprints, milestones."""

import uuid
from datetime import date, datetime

from sqlalchemy import (
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, JSONType, TimestampMixin, UUIDMixin

# One table for the whole hierarchy: requirement, epic -> story -> task -> subtask, and bugs.
ITEM_TYPES = ("requirement", "epic", "story", "task", "subtask", "bug")
PRIORITIES = ("low", "medium", "high", "critical")
REQUIREMENT_KINDS = ("business", "functional", "non_functional")
LINK_KINDS = ("blocks", "relates", "implements")
SPRINT_STATUSES = ("planned", "active", "completed")
MILESTONE_STATUSES = ("open", "reached", "missed")


class WorkItem(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "work_items"
    __table_args__ = (
        UniqueConstraint("project_id", "number"),
        Index("ix_work_items_project_status", "project_id", "status"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("organizations.id"), index=True, nullable=False
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("projects.id"), index=True, nullable=False
    )
    number: Mapped[int] = mapped_column(Integer, nullable=False)  # shown as KEY-number
    type: Mapped[str] = mapped_column(String(20), nullable=False)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("work_items.id"))
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    acceptance_criteria: Mapped[str] = mapped_column(Text, default="", nullable=False)
    requirement_kind: Mapped[str | None] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(30), nullable=False)  # a board column key
    priority: Mapped[str] = mapped_column(String(10), default="medium", nullable=False)
    assignee_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id"), index=True)
    reporter_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id"), nullable=False)
    story_points: Mapped[int | None] = mapped_column(Integer)
    sprint_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("sprints.id"), index=True)
    milestone_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("milestones.id"))
    due_date: Mapped[date | None] = mapped_column(Date)
    rank: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    labels: Mapped[list[str]] = mapped_column(JSONType, default=list, nullable=False)
    row_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Set when the item reaches the final board column, cleared if it is reopened.
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class WorkItemLink(Base, UUIDMixin, TimestampMixin):
    """`from_id` blocks / relates to / implements `to_id`. Dependencies are `blocks` links."""

    __tablename__ = "work_item_links"
    __table_args__ = (UniqueConstraint("from_id", "to_id", "kind"),)

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("organizations.id"), index=True, nullable=False
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("projects.id"), index=True, nullable=False
    )
    from_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("work_items.id"), nullable=False)
    to_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("work_items.id"), nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)


class Comment(Base, UUIDMixin, TimestampMixin):
    """Comment on a work item or an artifact (`entity_type` is `work_item` or `artifact`)."""

    __tablename__ = "comments"
    __table_args__ = (Index("ix_comments_entity", "entity_type", "entity_id"),)

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("organizations.id"), index=True, nullable=False
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("projects.id"), index=True, nullable=False
    )
    entity_type: Mapped[str] = mapped_column(String(20), nullable=False)
    entity_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    author_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id"), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)


class Sprint(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "sprints"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("organizations.id"), index=True, nullable=False
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("projects.id"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    goal: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="planned", nullable=False)
    start_date: Mapped[date | None] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)


class Milestone(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "milestones"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("organizations.id"), index=True, nullable=False
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("projects.id"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="open", nullable=False)
