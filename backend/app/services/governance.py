"""Audit log, activity feed and notification writers. Callers own the transaction (commit)."""

import uuid

from sqlalchemy.orm import Session

from app.core.logging import client_ip_var, request_id_var
from app.models import ActivityLog, AuditLog, Notification


def record_audit(
    session: Session,
    *,
    org_id: uuid.UUID,
    actor_id: uuid.UUID | None,
    action: str,
    entity_type: str,
    entity_id: object | None = None,
    before: dict[str, object] | None = None,
    after: dict[str, object] | None = None,
) -> None:
    """Never pass secrets (passwords, tokens) in before/after."""
    session.add(
        AuditLog(
            organization_id=org_id,
            actor_id=actor_id,
            action=action,
            entity_type=entity_type,
            entity_id=str(entity_id) if entity_id is not None else None,
            before=before,
            after=after,
            ip=client_ip_var.get(),
            request_id=request_id_var.get(),
        )
    )


def record_activity(
    session: Session,
    *,
    org_id: uuid.UUID,
    project_id: uuid.UUID | None,
    actor_id: uuid.UUID | None,
    verb: str,
    entity_type: str,
    entity_id: object | None,
    summary: str,
) -> None:
    session.add(
        ActivityLog(
            organization_id=org_id,
            project_id=project_id,
            actor_id=actor_id,
            verb=verb,
            entity_type=entity_type,
            entity_id=str(entity_id) if entity_id is not None else None,
            summary=summary,
        )
    )


def notify(
    session: Session,
    *,
    org_id: uuid.UUID,
    user_id: uuid.UUID,
    type_: str,
    title: str,
    body: str = "",
    entity_type: str | None = None,
    entity_id: object | None = None,
) -> None:
    session.add(
        Notification(
            organization_id=org_id,
            user_id=user_id,
            type=type_,
            title=title,
            body=body,
            entity_type=entity_type,
            entity_id=str(entity_id) if entity_id is not None else None,
        )
    )
