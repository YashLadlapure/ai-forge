"""Registration, login, refresh-token rotation, logout and password recovery."""

import logging
import re
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError, bad_request, conflict, unauthorized
from app.core.security import (
    DUMMY_HASH,
    as_utc,
    create_access_token,
    hash_password,
    hash_token,
    new_opaque_token,
    validate_password_strength,
    verify_password,
)
from app.models import (
    Invitation,
    Organization,
    OrganizationMember,
    PasswordResetToken,
    RefreshToken,
    User,
)
from app.schemas.auth import (
    LoginRequest,
    OrgBrief,
    RegisterRequest,
    SessionUser,
    TokenResponse,
)
from app.services.governance import record_audit

log = logging.getLogger("aiforge.auth")


@dataclass
class IssuedSession:
    response: TokenResponse
    refresh_token: str


def _slugify(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:60] or "org"
    return f"{base}-{secrets.token_hex(3)}"


def _issue(
    session: Session,
    user: User,
    member: OrganizationMember,
    org: Organization,
    family_id: uuid.UUID | None = None,
) -> IssuedSession:
    settings = get_settings()
    raw = new_opaque_token()
    session.add(
        RefreshToken(
            user_id=user.id,
            organization_id=org.id,
            family_id=family_id or uuid.uuid4(),
            token_hash=hash_token(raw),
            expires_at=datetime.now(UTC) + timedelta(days=settings.refresh_token_days),
        )
    )
    access, expires_in = create_access_token(user.id, org.id)
    response = TokenResponse(
        access_token=access,
        expires_in=expires_in,
        user=SessionUser(
            id=user.id,
            email=user.email,
            display_name=user.display_name,
            org=OrgBrief(id=org.id, name=org.name, role=member.org_role),
        ),
    )
    return IssuedSession(response=response, refresh_token=raw)


def _first_membership(
    session: Session, user_id: uuid.UUID
) -> tuple[OrganizationMember, Organization] | None:
    row = session.execute(
        select(OrganizationMember, Organization)
        .join(Organization, Organization.id == OrganizationMember.organization_id)
        .where(OrganizationMember.user_id == user_id)
        .order_by(OrganizationMember.created_at)
        .limit(1)
    ).first()
    return (row[0], row[1]) if row else None


def register(session: Session, body: RegisterRequest) -> IssuedSession:
    validate_password_strength(body.password)
    email = body.email.lower()
    if session.scalar(select(User).where(User.email == email)):
        raise conflict("An account with this email already exists", "email_taken")

    invitation: Invitation | None = None
    if body.invite_token:
        invitation = session.scalar(
            select(Invitation).where(Invitation.token_hash == hash_token(body.invite_token))
        )
        if (
            invitation is None
            or invitation.accepted_at is not None
            or as_utc(invitation.expires_at) < datetime.now(UTC)
            or invitation.email != email
        ):
            raise bad_request("Invitation is invalid or expired", "invalid_invitation")
        org = session.get(Organization, invitation.organization_id)
        assert org is not None
        role = invitation.org_role
    else:
        if not body.organization_name:
            raise bad_request("Organization name is required", "organization_required")
        org = Organization(
            name=body.organization_name.strip(), slug=_slugify(body.organization_name)
        )
        session.add(org)
        role = "org_admin"  # the first registrant administers the new organization

    user = User(
        email=email,
        password_hash=hash_password(body.password),
        display_name=body.display_name.strip(),
    )
    session.add(user)
    session.flush()
    member = OrganizationMember(organization_id=org.id, user_id=user.id, org_role=role)
    session.add(member)
    if invitation:
        invitation.accepted_at = datetime.now(UTC)
    user.last_login_at = datetime.now(UTC)
    record_audit(
        session,
        org_id=org.id,
        actor_id=user.id,
        action="auth.register",
        entity_type="user",
        entity_id=user.id,
        after={"email": email, "org_role": role, "via_invitation": invitation is not None},
    )
    issued = _issue(session, user, member, org)
    session.commit()
    return issued


def login(session: Session, body: LoginRequest) -> IssuedSession:
    settings = get_settings()
    email = body.email.lower()
    user = session.scalar(select(User).where(User.email == email))
    if user is None:
        verify_password(DUMMY_HASH, body.password)  # equalize timing for unknown emails
        raise unauthorized("Invalid email or password", "invalid_credentials")

    now = datetime.now(UTC)
    membership = _first_membership(session, user.id)
    if user.locked_until and as_utc(user.locked_until) > now:
        raise AppError(429, "account_locked", "Too many failed attempts. Try again later.")

    if not user.is_active or not verify_password(user.password_hash, body.password):
        user.failed_login_count += 1
        if user.failed_login_count >= settings.max_failed_logins:
            user.locked_until = now + timedelta(minutes=settings.lockout_minutes)
            user.failed_login_count = 0
        if membership:
            record_audit(
                session,
                org_id=membership[1].id,
                actor_id=user.id,
                action="auth.login_failed",
                entity_type="user",
                entity_id=user.id,
            )
        session.commit()
        raise unauthorized("Invalid email or password", "invalid_credentials")

    if membership is None:
        raise AppError(403, "no_organization", "Your account does not belong to an organization")
    member, org = membership
    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = now
    record_audit(
        session,
        org_id=org.id,
        actor_id=user.id,
        action="auth.login",
        entity_type="user",
        entity_id=user.id,
    )
    issued = _issue(session, user, member, org)
    session.commit()
    return issued


def refresh(session: Session, raw_token: str | None) -> IssuedSession:
    if not raw_token:
        raise unauthorized("Missing refresh token", "invalid_refresh_token")
    row = session.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw_token))
    )
    if row is None:
        raise unauthorized("Invalid refresh token", "invalid_refresh_token")

    now = datetime.now(UTC)
    if row.revoked_at is not None:
        # A rotated token was presented again: treat the whole family as stolen.
        session.execute(
            update(RefreshToken)
            .where(RefreshToken.family_id == row.family_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        record_audit(
            session,
            org_id=row.organization_id,
            actor_id=row.user_id,
            action="auth.refresh_reuse_detected",
            entity_type="user",
            entity_id=row.user_id,
        )
        session.commit()
        raise unauthorized("Invalid refresh token", "invalid_refresh_token")
    if as_utc(row.expires_at) < now:
        raise unauthorized("Refresh token expired", "invalid_refresh_token")

    user = session.get(User, row.user_id)
    member = session.scalar(
        select(OrganizationMember).where(
            OrganizationMember.user_id == row.user_id,
            OrganizationMember.organization_id == row.organization_id,
        )
    )
    org = session.get(Organization, row.organization_id)
    if user is None or not user.is_active or member is None or org is None:
        raise unauthorized("Invalid refresh token", "invalid_refresh_token")

    row.revoked_at = now
    issued = _issue(session, user, member, org, family_id=row.family_id)
    session.commit()
    return issued


def logout(session: Session, raw_token: str | None) -> None:
    if not raw_token:
        return
    row = session.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw_token))
    )
    if row is None:
        return
    session.execute(
        update(RefreshToken)
        .where(RefreshToken.family_id == row.family_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )
    record_audit(
        session,
        org_id=row.organization_id,
        actor_id=row.user_id,
        action="auth.logout",
        entity_type="user",
        entity_id=row.user_id,
    )
    session.commit()


def forgot_password(session: Session, email: str) -> None:
    """Always succeeds from the caller's view so accounts cannot be enumerated.

    No email provider is configured yet (decision D4). In development the reset link is written
    to the server log; in other environments nothing is delivered.
    """
    settings = get_settings()
    user = session.scalar(select(User).where(User.email == email.lower()))
    if user is None or not user.is_active:
        return
    raw = new_opaque_token()
    session.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=hash_token(raw),
            expires_at=datetime.now(UTC) + timedelta(minutes=settings.password_reset_minutes),
        )
    )
    session.commit()
    if settings.env == "development":
        log.info("DEV ONLY password reset token for %s: %s", user.email, raw)


def reset_password(session: Session, raw_token: str, new_password: str) -> None:
    validate_password_strength(new_password)
    row = session.scalar(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == hash_token(raw_token))
    )
    now = datetime.now(UTC)
    if row is None or row.used_at is not None or as_utc(row.expires_at) < now:
        raise bad_request("Reset token is invalid or expired", "invalid_reset_token")
    user = session.get(User, row.user_id)
    if user is None:
        raise bad_request("Reset token is invalid or expired", "invalid_reset_token")
    user.password_hash = hash_password(new_password)
    user.failed_login_count = 0
    user.locked_until = None
    row.used_at = now
    session.execute(  # sign out everywhere
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    membership = _first_membership(session, user.id)
    if membership:
        record_audit(
            session,
            org_id=membership[1].id,
            actor_id=user.id,
            action="auth.password_reset",
            entity_type="user",
            entity_id=user.id,
        )
    session.commit()
