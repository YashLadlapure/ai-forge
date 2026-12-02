"""Phase 7 tables: GitHub integration, test management and security findings."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, JSONType, TimestampMixin, UUIDMixin, utcnow

GIT_KINDS = ("branch", "commit", "pull_request")
TEST_RESULTS = ("pass", "fail", "blocked", "skipped")
FINDING_SEVERITIES = ("info", "low", "medium", "high", "critical")
FINDING_STATUSES = ("open", "triaged", "fixed", "accepted_risk", "false_positive")


def _org() -> Mapped[uuid.UUID]:
    return mapped_column(Uuid, ForeignKey("organizations.id"), index=True, nullable=False)


def _project() -> Mapped[uuid.UUID]:
    return mapped_column(Uuid, ForeignKey("projects.id"), index=True, nullable=False)


class GithubConnection(Base, UUIDMixin, TimestampMixin):
    """One read-only GitHub token per organization. The token is stored encrypted, never returned."""

    __tablename__ = "github_connections"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("organizations.id"), unique=True, nullable=False
    )
    account_login: Mapped[str] = mapped_column(String(120), nullable=False)
    token_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    created_by: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id"), nullable=False)


class RepositoryLink(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "repository_links"
    __table_args__ = (UniqueConstraint("project_id", "repo_full_name"),)

    organization_id: Mapped[uuid.UUID] = _org()
    project_id: Mapped[uuid.UUID] = _project()
    repo_full_name: Mapped[str] = mapped_column(String(200), index=True, nullable=False)
    default_branch: Mapped[str] = mapped_column(String(200), default="main", nullable=False)
    webhook_secret_encrypted: Mapped[str] = mapped_column(Text, nullable=False)


class GithubWebhookEvent(Base, UUIDMixin):
    """Delivery log used to ignore redeliveries. Holds no payload, only what was matched."""

    __tablename__ = "github_webhook_events"

    delivery_id: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    event: Mapped[str] = mapped_column(String(40), nullable=False)
    repo_full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    matched_items: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class GitLink(Base, UUIDMixin, TimestampMixin):
    """A branch, commit or pull request tied to a work item (by hand or by its key in a title)."""

    __tablename__ = "git_links"
    __table_args__ = (UniqueConstraint("work_item_id", "repository_link_id", "kind", "ref"),)

    organization_id: Mapped[uuid.UUID] = _org()
    project_id: Mapped[uuid.UUID] = _project()
    work_item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("work_items.id"), index=True, nullable=False
    )
    repository_link_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("repository_links.id"), nullable=False
    )
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    ref: Mapped[str] = mapped_column(String(200), nullable=False)  # branch, sha or PR number
    title: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    url: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    state: Mapped[str] = mapped_column(String(20), default="", nullable=False)  # open|merged|closed
    head_sha: Mapped[str] = mapped_column(String(64), default="", index=True, nullable=False)
    ci_state: Mapped[str] = mapped_column(String(20), default="", nullable=False)
    source: Mapped[str] = mapped_column(String(10), default="manual", nullable=False)


class TestCase(Base, UUIDMixin, TimestampMixin):
    __test__ = False  # not a pytest class
    __tablename__ = "test_cases"
    __table_args__ = (Index("ix_test_cases_project_status", "project_id", "status"),)

    organization_id: Mapped[uuid.UUID] = _org()
    project_id: Mapped[uuid.UUID] = _project()
    requirement_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("work_items.id"), index=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    kind: Mapped[str] = mapped_column(String(20), default="functional", nullable=False)
    preconditions: Mapped[str] = mapped_column(Text, default="", nullable=False)
    steps: Mapped[list[str]] = mapped_column(JSONType, default=list, nullable=False)
    expected: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[str] = mapped_column(String(10), default="active", nullable=False)
    source: Mapped[str] = mapped_column(String(60), default="manual", nullable=False)
    latest_result: Mapped[str] = mapped_column(String(10), default="", nullable=False)
    last_executed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id"), nullable=False)


class TestExecution(Base, UUIDMixin):
    __test__ = False
    __tablename__ = "test_executions"

    organization_id: Mapped[uuid.UUID] = _org()
    project_id: Mapped[uuid.UUID] = _project()
    test_case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("test_cases.id"), index=True, nullable=False
    )
    result: Mapped[str] = mapped_column(String(10), nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    build_ref: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    bug_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("work_items.id"))
    executed_by: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SecurityFinding(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "security_findings"
    __table_args__ = (UniqueConstraint("project_id", "fingerprint"),)

    organization_id: Mapped[uuid.UUID] = _org()
    project_id: Mapped[uuid.UUID] = _project()
    source: Mapped[str] = mapped_column(String(20), nullable=False)  # secret_scan|dependency_scan
    severity: Mapped[str] = mapped_column(String(10), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    location: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    detail: Mapped[str] = mapped_column(Text, default="", nullable=False)  # never holds a secret
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(15), default="open", nullable=False)
    status_note: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_by: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id"), nullable=False)


DEPLOY_ENVIRONMENTS = ("development", "staging", "production")
DEPLOY_STATUSES = ("succeeded", "failed", "rolled_back")


class Deployment(Base, UUIDMixin, TimestampMixin):
    """A deployment someone recorded. The platform does not deploy anything itself."""

    __tablename__ = "deployments"
    __table_args__ = (Index("ix_deployments_project_time", "project_id", "deployed_at"),)

    organization_id: Mapped[uuid.UUID] = _org()
    project_id: Mapped[uuid.UUID] = _project()
    environment: Mapped[str] = mapped_column(String(15), nullable=False)
    version: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[str] = mapped_column(String(15), nullable=False)
    git_ref: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    deployed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    created_by: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id"), nullable=False)
