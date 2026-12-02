import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core.deps import AuthContext, require_org_perm
from app.core.permissions import Perm
from app.schemas.common import Page
from app.schemas.dashboard import AuditOut
from app.schemas.org import InviteRequest, InviteResponse, MemberOut, RoleUpdate
from app.services import dashboard as dashboard_service
from app.services import org as org_service

router = APIRouter(prefix="/org", tags=["organization"])
Admin = Annotated[AuthContext, Depends(require_org_perm(Perm.ORG_MANAGE_MEMBERS))]
Auditor = Annotated[AuthContext, Depends(require_org_perm(Perm.ORG_VIEW_AUDIT))]


@router.get("/members", response_model=list[MemberOut])
def members(ctx: Admin) -> list[MemberOut]:
    return org_service.list_members(ctx)


@router.post("/invitations", response_model=InviteResponse, status_code=201)
def invite(body: InviteRequest, ctx: Admin) -> InviteResponse:
    return org_service.invite(ctx, body)


@router.patch("/members/{user_id}", status_code=204)
def change_role(user_id: uuid.UUID, body: RoleUpdate, ctx: Admin) -> None:
    org_service.update_role(ctx, user_id, body.org_role)


@router.delete("/members/{user_id}", status_code=204)
def remove(user_id: uuid.UUID, ctx: Admin) -> None:
    org_service.remove_member(ctx, user_id)


@router.get("/audit-logs", response_model=Page[AuditOut])
def audit_logs(
    ctx: Auditor,
    action: str | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> Page[AuditOut]:
    return dashboard_service.audit_logs(ctx, action, page, page_size)
