"""Encryption of stored integration credentials (Fernet: AES-128-CBC with HMAC-SHA256)."""

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings
from app.core.errors import AppError


def _fernet() -> Fernet:
    s = get_settings()
    material = (
        s.credential_encryption_key.get_secret_value()
        if s.credential_encryption_key
        else s.jwt_secret
    )
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(material.encode()).digest()))


def encrypt(plain: str) -> str:
    return _fernet().encrypt(plain.encode()).decode()


def decrypt(token: str) -> str:
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken:
        raise AppError(
            500, "credential_unreadable", "A stored credential cannot be read; reconnect it."
        ) from None
