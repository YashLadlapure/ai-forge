"""FastAPI dependencies: authentication context and permission checks."""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.core.errors import forbidden, unauthorized
from app.core.permissions import Perm, org_permissions
from app.core.security import decode_access_token
from app.models import OrganizationMember, User

_bearer = HTTPBearer(auto_error=False)
DbSession = Annotated[Session, Depends(get_session)]


@dataclass
class AuthContext:
    """Who is calling, in which organization. Every repository query is scoped by this."""

    user: User
    org_id: uuid.UUID
    org_role: str
    session: Session

    @property
    def perms(self) -> frozenset[Perm]:
        return org_permissions(self.org_role)


def get_auth_context(
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    session: DbSession,
) -> AuthContext:
    if creds is None:
        raise unauthorized()
    user_id, org_id = decode_access_token(creds.credentials)
    user = session.get(User, user_id)
    if user is None or not user.is_active:
        raise unauthorized("Invalid or expired token", "invalid_token")
    member = session.scalar(
        select(OrganizationMember).where(
            OrganizationMember.user_id == user_id, OrganizationMember.organization_id == org_id
        )
    )
    if member is None:  # removed from the organization after the token was issued
        raise unauthorized("Invalid or expired token", "invalid_token")
    return AuthContext(user=user, org_id=org_id, org_role=member.org_role, session=session)


Auth = Annotated[AuthContext, Depends(get_auth_context)]


def require_org_perm(perm: Perm) -> Callable[[AuthContext], AuthContext]:
    def checker(ctx: Auth) -> AuthContext:
        if perm not in ctx.perms:
            raise forbidden()
        return ctx

    return checker
