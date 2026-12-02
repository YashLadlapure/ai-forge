"""AI tables: registered models, agent runs and the per-call provenance of each run."""

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, JSONType, TimestampMixin, UUIDMixin, utcnow


class ModelConfig(Base, UUIDMixin, TimestampMixin):
    """A model an organization has registered for agents to use."""

    __tablename__ = "model_configs"
    __table_args__ = (UniqueConstraint("organization_id", "provider", "model"),)

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("organizations.id"), index=True, nullable=False
    )
    provider: Mapped[str] = mapped_column(String(20), nullable=False)
    model: Mapped[str] = mapped_column(String(120), nullable=False)
    label: Mapped[str] = mapped_column(String(120), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    temperature: Mapped[float] = mapped_column(default=0.2, nullable=False)


class AgentRun(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "agent_runs"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("organizations.id"), index=True, nullable=False
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("projects.id"), index=True, nullable=False
    )
    agent_key: Mapped[str] = mapped_column(String(40), nullable=False)
    requested_by: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id"), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="queued", nullable=False)
    task: Mapped[str] = mapped_column(Text, nullable=False)
    feedback: Mapped[str] = mapped_column(Text, default="", nullable=False)
    input_artifact_ids: Mapped[list[str]] = mapped_column(JSONType, default=list, nullable=False)
    target_artifact_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("artifacts.id"))
    stage_key: Mapped[str | None] = mapped_column(String(40))
    title: Mapped[str | None] = mapped_column(String(200))
    requested_model_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    submit_for_approval: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    use_memory: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # Which project-memory passages were put in the prompt (for provenance).
    context_refs: Mapped[list[dict[str, object]] | None] = mapped_column(JSONType)
    # Validated structured output, kept for inspection even if applying it to an artifact fails.
    output: Mapped[dict[str, object] | None] = mapped_column(JSONType)
    error: Mapped[str | None] = mapped_column(Text)
    provider: Mapped[str | None] = mapped_column(String(20))
    model: Mapped[str | None] = mapped_column(String(120))
    prompt_version: Mapped[str | None] = mapped_column(String(40))
    tokens_in: Mapped[int | None] = mapped_column(Integer)
    tokens_out: Mapped[int | None] = mapped_column(Integer)
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    result_artifact_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("artifacts.id"), index=True
    )
    result_version: Mapped[int | None] = mapped_column(Integer)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ModelCall(Base, UUIDMixin):
    """One call to a provider. A run has several when it retries or falls back."""

    __tablename__ = "model_calls"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("organizations.id"), index=True, nullable=False
    )
    run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("agent_runs.id"), index=True, nullable=False
    )
    provider: Mapped[str] = mapped_column(String(20), nullable=False)
    model: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)  # ok | error | invalid_output
    error: Mapped[str | None] = mapped_column(Text)
    tokens_in: Mapped[int | None] = mapped_column(Integer)
    tokens_out: Mapped[int | None] = mapped_column(Integer)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class ModelVersion(Base, UUIDMixin, TimestampMixin):
    """A fine-tuned model you trained. Weights live outside Git; this records what and how."""

    __tablename__ = "model_versions"
    __table_args__ = (UniqueConstraint("organization_id", "name", "version"),)

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("organizations.id"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    version: Mapped[str] = mapped_column(String(40), nullable=False)
    base_model: Mapped[str] = mapped_column(String(200), nullable=False)
    license: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="registered", nullable=False)
    training_config: Mapped[dict[str, object]] = mapped_column(
        JSONType, default=dict, nullable=False
    )
    dataset_card: Mapped[dict[str, object]] = mapped_column(JSONType, default=dict, nullable=False)
    # Filled only from a recorded evaluation run; never estimated.
    eval_metrics: Mapped[dict[str, object] | None] = mapped_column(JSONType)
    artifact_uri: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_by: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id"), nullable=False)
