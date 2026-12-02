"""Role -> permission catalog (see docs/product/PERMISSIONS.md).

Organization roles, project roles and the work/artifact/workflow verbs. Artifact-level
overrides are stored in `artifact_permissions` and applied by services.artifacts (ADR-008).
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
    WORK_EDIT = "work.edit"
    SPRINT_MANAGE = "sprint.manage"
    WORKFLOW_MANAGE = "workflow.manage"
    ARTIFACT_EDIT = "artifact.edit"
    ARTIFACT_APPROVE = "artifact.approve"
    SECURITY_MANAGE = "security.manage"
    DEPLOY_RECORD = "deploy.record"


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

_VIEW = frozenset({Perm.PROJECT_VIEW})
_CONTRIBUTOR = _VIEW | {Perm.WORK_EDIT, Perm.ARTIFACT_EDIT}
_PM = _CONTRIBUTOR | {
    Perm.PROJECT_EDIT,
    Perm.PROJECT_MANAGE_MEMBERS,
    Perm.SPRINT_MANAGE,
    Perm.WORKFLOW_MANAGE,
    Perm.ARTIFACT_APPROVE,
}
_SECURITY_ROLES = frozenset({"security_engineer", "devops_engineer"})
_DEPLOY_ROLES = frozenset({"project_manager", "devops_engineer"})
_BASE_PERMS: dict[str, frozenset[Perm]] = {
    role: (
        _PM | {Perm.SECURITY_MANAGE}
        if role == "project_manager"
        else _VIEW
        if role == "viewer"
        else _CONTRIBUTOR | {Perm.SECURITY_MANAGE}
        if role in _SECURITY_ROLES
        else _CONTRIBUTOR
    )
    for role in PROJECT_ROLES
}
PROJECT_ROLE_PERMS: dict[str, frozenset[Perm]] = {
    role: perms | {Perm.DEPLOY_RECORD} if role in _DEPLOY_ROLES else perms
    for role, perms in _BASE_PERMS.items()
}


def org_permissions(role: str) -> frozenset[Perm]:
    return ORG_ROLE_PERMS.get(role, frozenset())


def project_permissions(roles: Iterable[str]) -> frozenset[Perm]:
    perms: set[Perm] = set()
    for role in roles:
        perms |= PROJECT_ROLE_PERMS.get(role, frozenset())
    return frozenset(perms)
