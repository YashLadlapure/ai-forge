from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, Response
from pydantic import BaseModel

from app.core.config import get_settings
from app.core.deps import Auth, DbSession
from app.core.ratelimit import auth_rate_limit
from app.models import Organization
from app.schemas.auth import (
    ForgotPasswordRequest,
    LoginRequest,
    OrgBrief,
    ProfileUpdate,
    RegisterRequest,
    ResetPasswordRequest,
    SessionUser,
    TokenResponse,
)
from app.services import auth as auth_service
from app.services.governance import record_audit

router = APIRouter(prefix="/auth", tags=["auth"])
REFRESH_COOKIE = "aiforge_refresh"
_limited = [Depends(auth_rate_limit)]


def _set_cookie(response: Response, token: str) -> None:
    s = get_settings()
    response.set_cookie(
        REFRESH_COOKIE,
        token,
        max_age=s.refresh_token_days * 86400,
        httponly=True,
        secure=s.cookie_secure,
        samesite="lax",
        path="/api/v1/auth",
    )


def _respond(response: Response, issued: auth_service.IssuedSession) -> TokenResponse:
    _set_cookie(response, issued.refresh_token)
    return issued.response


@router.post("/register", response_model=TokenResponse, status_code=201, dependencies=_limited)
def register(body: RegisterRequest, response: Response, session: DbSession) -> TokenResponse:
    return _respond(response, auth_service.register(session, body))


@router.post("/login", response_model=TokenResponse, dependencies=_limited)
def login(body: LoginRequest, response: Response, session: DbSession) -> TokenResponse:
    return _respond(response, auth_service.login(session, body))


@router.post("/refresh", response_model=TokenResponse, dependencies=_limited)
def refresh(
    response: Response,
    session: DbSession,
    token: Annotated[str | None, Cookie(alias=REFRESH_COOKIE)] = None,
) -> TokenResponse:
    return _respond(response, auth_service.refresh(session, token))


@router.post("/logout", status_code=204)
def logout(
    response: Response,
    session: DbSession,
    token: Annotated[str | None, Cookie(alias=REFRESH_COOKIE)] = None,
) -> None:
    auth_service.logout(session, token)
    response.delete_cookie(REFRESH_COOKIE, path="/api/v1/auth")


class Accepted(BaseModel):
    message: str


@router.post("/forgot-password", status_code=202, response_model=Accepted, dependencies=_limited)
def forgot_password(body: ForgotPasswordRequest, session: DbSession) -> Accepted:
    auth_service.forgot_password(session, body.email)
    return Accepted(message="If an account exists for that email, a reset link has been issued.")


@router.post("/reset-password", status_code=204, dependencies=_limited)
def reset_password(body: ResetPasswordRequest, session: DbSession) -> None:
    auth_service.reset_password(session, body.token, body.new_password)


me_router = APIRouter(tags=["auth"])


@me_router.get("/me", response_model=SessionUser)
def me(ctx: Auth) -> SessionUser:
    org = ctx.session.get(Organization, ctx.org_id)
    return SessionUser(
        id=ctx.user.id,
        email=ctx.user.email,
        display_name=ctx.user.display_name,
        org=OrgBrief(id=ctx.org_id, name=org.name if org else "", role=ctx.org_role),
    )


@me_router.patch("/me", response_model=SessionUser)
def update_me(body: ProfileUpdate, ctx: Auth) -> SessionUser:
    before = ctx.user.display_name
    ctx.user.display_name = body.display_name.strip()
    record_audit(
        ctx.session,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action="user.profile_updated",
        entity_type="user",
        entity_id=ctx.user.id,
        before={"display_name": before},
        after={"display_name": ctx.user.display_name},
    )
    ctx.session.commit()
    return me(ctx)
