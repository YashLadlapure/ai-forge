"""Role -> permission catalog (see docs/product/PERMISSIONS.md).

Phase 2 implements organization roles and the project-level subset needed for projects and
membership. Artifact-level overrides and the remaining verbs arrive in Phase 3 (ADR-008).
"""

from collections.abc import Iterable
from enum import StrEnum


class Perm(StrEnum):
    ORG_MANAGE_MEMBERS = "org.manage_members"
    ORG_VIEW_AUDIT = "org.view_audit"
    PROJECT_CREATE = "project.create"
    PROJECT_VIEW = "project.view"
    PROJECT_EDIT = "project.edit"
    PROJECT_MANAGE_MEMBERS = "project.manage_members"


ORG_ROLES = ("org_admin", "org_member")
PROJECT_ROLES = (
    "project_manager",
    "business_analyst",
    "architect",
    "designer",
    "developer",
    "qa_engineer",
    "security_engineer",
    "devops_engineer",
    "data_ml_engineer",
    "viewer",
)

ORG_ROLE_PERMS: dict[str, frozenset[Perm]] = {
    "org_admin": frozenset({Perm.ORG_MANAGE_MEMBERS, Perm.ORG_VIEW_AUDIT, Perm.PROJECT_CREATE}),
    "org_member": frozenset({Perm.PROJECT_CREATE}),
}

_PM = frozenset({Perm.PROJECT_VIEW, Perm.PROJECT_EDIT, Perm.PROJECT_MANAGE_MEMBERS})
_VIEW = frozenset({Perm.PROJECT_VIEW})
PROJECT_ROLE_PERMS: dict[str, frozenset[Perm]] = {
    role: (_PM if role == "project_manager" else _VIEW) for role in PROJECT_ROLES
}


def org_permissions(role: str) -> frozenset[Perm]:
    return ORG_ROLE_PERMS.get(role, frozenset())


def project_permissions(roles: Iterable[str]) -> frozenset[Perm]:
    perms: set[Perm] = set()
    for role in roles:
        perms |= PROJECT_ROLE_PERMS.get(role, frozenset())
    return frozenset(perms)
