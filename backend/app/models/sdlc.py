"""SDLC tables: workflow stages, artifacts with versions, approvals."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, JSONType, TimestampMixin, UUIDMixin, utcnow

STAGE_STATUSES = ("pending", "active", "completed")
ARTIFACT_STATUSES = ("draft", "in_review", "approved", "rejected", "archived")
APPROVAL_STATUSES = ("pending", "approved", "rejected", "revision_requested")
RELATIONSHIP_KINDS = ("derived_from", "implements", "verifies", "relates")


class WorkflowStage(Base, UUIDMixin, TimestampMixin):
    """One SDLC phase of a project, created from the methodology template."""

    __tablename__ = "workflow_stages"
    __table_args__ = (UniqueConstraint("project_id", "key"),)

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("organizations.id"), index=True, nullable=False
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("projects.id"), index=True, nullable=False
    )
    key: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False)
    # Exit criteria: {"artifact_types": [...], "approval_required": bool}. Entry criteria are the
    # previous stage's exit criteria, so only one list is stored.
    exit_criteria: Mapped[dict[str, object]] = mapped_column(JSONType, default=dict, nullable=False)
    owner_roles: Mapped[list[str]] = mapped_column(JSONType, default=list, nullable=False)


class WorkflowEvent(Base, UUIDMixin):
    """Workflow history: every stage transition, with who and why."""

    __tablename__ = "workflow_events"
    __table_args__ = (Index("ix_workflow_events_project", "project_id", "created_at"),)

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("organizations.id"), nullable=False
    )
    project_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("projects.id"), nullable=False)
    stage_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("workflow_stages.id"), nullable=False
    )
    actor_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id"), nullable=False)
    from_status: Mapped[str] = mapped_column(String(20), nullable=False)
    to_status: Mapped[str] = mapped_column(String(20), nullable=False)
    note: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Artifact(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "artifacts"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("organizations.id"), index=True, nullable=False
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("projects.id"), index=True, nullable=False
    )
    type: Mapped[str] = mapped_column(String(40), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    stage_key: Mapped[str | None] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(20), default="draft", nullable=False)
    owner_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id"), nullable=False)
    current_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    approved_version: Mapped[int | None] = mapped_column(Integer)
    row_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ArtifactVersion(Base, UUIDMixin):
    """Immutable content snapshot. Editing an artifact always adds a new version."""

    __tablename__ = "artifact_versions"
    __table_args__ = (UniqueConstraint("artifact_id", "number"),)

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("organizations.id"), nullable=False
    )
    artifact_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("artifacts.id"), index=True, nullable=False
    )
    number: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, default="", nullable=False)
    change_note: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    author_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ArtifactRelationship(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "artifact_relationships"
    __table_args__ = (UniqueConstraint("from_id", "to_id", "kind"),)

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("organizations.id"), index=True, nullable=False
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("projects.id"), index=True, nullable=False
    )
    from_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("artifacts.id"), nullable=False)
    to_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("artifacts.id"), nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)


class ArtifactPermission(Base, UUIDMixin, TimestampMixin):
    """Per-artifact override for a user or a project role. Deny wins over allow (PERMISSIONS.md)."""

    __tablename__ = "artifact_permissions"
    __table_args__ = (UniqueConstraint("artifact_id", "subject_type", "subject", "action"),)

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("organizations.id"), nullable=False
    )
    artifact_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("artifacts.id"), index=True, nullable=False
    )
    subject_type: Mapped[str] = mapped_column(String(10), nullable=False)  # user | role
    subject: Mapped[str] = mapped_column(String(64), nullable=False)  # user id or role name
    action: Mapped[str] = mapped_column(String(10), nullable=False)  # view | edit
    effect: Mapped[str] = mapped_column(String(10), nullable=False)  # allow | deny


class ApprovalRequest(Base, UUIDMixin, TimestampMixin):
    """Approval gate. Phase 3 covers artifacts; AI proposals reuse this table in Phase 4."""

    __tablename__ = "approval_requests"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("organizations.id"), index=True, nullable=False
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("projects.id"), index=True, nullable=False
    )
    artifact_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("artifacts.id"), index=True, nullable=False
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False)
    requested_by: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id"), nullable=False)
    decided_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    comments: Mapped[str] = mapped_column(Text, default="", nullable=False)
