"""Organization membership management (org admins only; enforced in the API layer)."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, select

from app.core.config import get_settings
from app.core.deps import AuthContext
from app.core.errors import bad_request, conflict, not_found
from app.core.security import hash_token, new_opaque_token
from app.models import Invitation, OrganizationMember, ProjectMember, User
from app.schemas.org import InviteRequest, InviteResponse, MemberOut
from app.services.governance import record_audit


def list_members(ctx: AuthContext) -> list[MemberOut]:
    rows = ctx.session.execute(
        select(OrganizationMember, User)
        .join(User, User.id == OrganizationMember.user_id)
        .where(OrganizationMember.organization_id == ctx.org_id)
        .order_by(User.display_name)
    ).all()
    return [
        MemberOut(
            user_id=u.id,
            email=u.email,
            display_name=u.display_name,
            org_role=m.org_role,
            is_active=u.is_active,
        )
        for m, u in rows
    ]


def invite(ctx: AuthContext, body: InviteRequest) -> InviteResponse:
    s = ctx.session
    email = body.email.lower()
    existing_user = s.scalar(select(User).where(User.email == email))
    if existing_user and s.scalar(
        select(OrganizationMember).where(
            OrganizationMember.organization_id == ctx.org_id,
            OrganizationMember.user_id == existing_user.id,
        )
    ):
        raise conflict("This person is already a member", "already_member")
    s.execute(  # replace any older pending invitation for the same email
        delete(Invitation).where(
            Invitation.organization_id == ctx.org_id,
            Invitation.email == email,
            Invitation.accepted_at.is_(None),
        )
    )
    raw = new_opaque_token()
    inv = Invitation(
        organization_id=ctx.org_id,
        email=email,
        org_role=body.org_role,
        token_hash=hash_token(raw),
        invited_by=ctx.user.id,
        expires_at=datetime.now(UTC) + timedelta(days=get_settings().invitation_days),
    )
    s.add(inv)
    s.flush()
    record_audit(
        s,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action="org.invite_created",
        entity_type="invitation",
        entity_id=inv.id,
        after={"email": email, "org_role": body.org_role},
    )
    s.commit()
    return InviteResponse(
        id=inv.id, email=email, org_role=inv.org_role, expires_at=inv.expires_at, invite_token=raw
    )


def _admin_count(ctx: AuthContext) -> int:
    return (
        ctx.session.scalar(
            select(func.count())
            .select_from(OrganizationMember)
            .where(
                OrganizationMember.organization_id == ctx.org_id,
                OrganizationMember.org_role == "org_admin",
            )
        )
        or 0
    )


def _get_member(ctx: AuthContext, user_id: uuid.UUID) -> OrganizationMember:
    member = ctx.session.scalar(
        select(OrganizationMember).where(
            OrganizationMember.organization_id == ctx.org_id,
            OrganizationMember.user_id == user_id,
        )
    )
    if member is None:
        raise not_found("Member")
    return member


def update_role(ctx: AuthContext, user_id: uuid.UUID, org_role: str) -> None:
    member = _get_member(ctx, user_id)
    if member.org_role == "org_admin" and org_role != "org_admin" and _admin_count(ctx) <= 1:
        raise bad_request("An organization needs at least one admin", "last_admin")
    before = member.org_role
    member.org_role = org_role
    record_audit(
        ctx.session,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action="org.member_role_changed",
        entity_type="user",
        entity_id=user_id,
        before={"org_role": before},
        after={"org_role": org_role},
    )
    ctx.session.commit()


def remove_member(ctx: AuthContext, user_id: uuid.UUID) -> None:
    member = _get_member(ctx, user_id)
    if member.org_role == "org_admin" and _admin_count(ctx) <= 1:
        raise bad_request("An organization needs at least one admin", "last_admin")
    ctx.session.execute(
        delete(ProjectMember).where(
            ProjectMember.organization_id == ctx.org_id, ProjectMember.user_id == user_id
        )
    )
    ctx.session.delete(member)
    record_audit(
        ctx.session,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action="org.member_removed",
        entity_type="user",
        entity_id=user_id,
    )
    ctx.session.commit()
