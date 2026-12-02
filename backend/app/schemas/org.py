import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr

OrgRole = Literal["org_admin", "org_member"]


class MemberOut(BaseModel):
    user_id: uuid.UUID
    email: str
    display_name: str
    org_role: str
    is_active: bool


class InviteRequest(BaseModel):
    email: EmailStr
    org_role: OrgRole = "org_member"


class InviteResponse(BaseModel):
    id: uuid.UUID
    email: str
    org_role: str
    expires_at: datetime
    # Shown exactly once. No email provider is configured yet, so the admin shares it manually.
    invite_token: str


class RoleUpdate(BaseModel):
    org_role: OrgRole
