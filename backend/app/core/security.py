"""Password hashing (Argon2id), JWT access tokens and opaque refresh/reset tokens."""

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core.config import get_settings
from app.core.errors import AppError, unauthorized

_hasher = PasswordHasher()  # argon2-cffi defaults to Argon2id
DUMMY_HASH = _hasher.hash("timing-equalizer-not-a-real-password")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def validate_password_strength(password: str) -> None:
    if len(password) < 12:
        raise AppError(422, "weak_password", "Password must be at least 12 characters")
    if len(password) > 128:
        raise AppError(422, "weak_password", "Password must be at most 128 characters")
    if len(set(password)) < 5 or password.lower() in {"password1234", "123456789012"}:
        raise AppError(422, "weak_password", "Password is too easy to guess")


def as_utc(value: datetime) -> datetime:
    """SQLite returns naive datetimes; treat them as UTC."""
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def create_access_token(user_id: uuid.UUID, org_id: uuid.UUID) -> tuple[str, int]:
    s = get_settings()
    now = datetime.now(UTC)
    expires = now + timedelta(minutes=s.access_token_minutes)
    claims: dict[str, Any] = {
        "sub": str(user_id),
        "org": str(org_id),
        "iat": now,
        "exp": expires,
        "jti": uuid.uuid4().hex,
        "typ": "access",
    }
    return jwt.encode(claims, s.jwt_secret, algorithm="HS256"), s.access_token_minutes * 60


def decode_access_token(token: str) -> tuple[uuid.UUID, uuid.UUID]:
    try:
        claims = jwt.decode(
            token,
            get_settings().jwt_secret,
            algorithms=["HS256"],
            options={"require": ["exp", "iat", "sub", "org"]},
        )
        if claims.get("typ") != "access":
            raise unauthorized("Invalid token")
        return uuid.UUID(claims["sub"]), uuid.UUID(claims["org"])
    except (jwt.PyJWTError, ValueError) as exc:
        raise unauthorized("Invalid or expired token", "invalid_token") from exc


def new_opaque_token() -> str:
    return secrets.token_urlsafe(48)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
