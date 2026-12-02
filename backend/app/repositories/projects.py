"""Tenant-scoped project queries. Every function takes the organization (and user) explicitly."""

import uuid
from collections.abc import Sequence

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.models import Project, ProjectMember


def visible_projects(org_id: uuid.UUID, user_id: uuid.UUID) -> Select[Project, ProjectMember]:
    """Projects the user is a member of, inside their organization and not deleted."""
    return (
        select(Project, ProjectMember)
        .join(ProjectMember, ProjectMember.project_id == Project.id)
        .where(
            Project.organization_id == org_id,
            Project.deleted_at.is_(None),
            ProjectMember.organization_id == org_id,
            ProjectMember.user_id == user_id,
        )
    )


def get_with_membership(
    session: Session, org_id: uuid.UUID, user_id: uuid.UUID, project_id: uuid.UUID
) -> tuple[Project, ProjectMember] | None:
    row = session.execute(visible_projects(org_id, user_id).where(Project.id == project_id)).first()
    return (row[0], row[1]) if row else None


def member_counts(
    session: Session, org_id: uuid.UUID, project_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, int]:
    if not project_ids:
        return {}
    rows = session.execute(
        select(ProjectMember.project_id, func.count())
        .where(ProjectMember.organization_id == org_id, ProjectMember.project_id.in_(project_ids))
        .group_by(ProjectMember.project_id)
    ).all()
    return {pid: n for pid, n in rows}


def key_exists(session: Session, org_id: uuid.UUID, key: str) -> bool:
    return (
        session.scalar(
            select(Project.id).where(Project.organization_id == org_id, Project.key == key)
        )
        is not None
    )
