import uuid

from pydantic import BaseModel, EmailStr, Field

from app.schemas.common import ORMModel


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(max_length=128)
    display_name: str = Field(min_length=1, max_length=120)
    organization_name: str | None = Field(default=None, min_length=2, max_length=200)
    invite_token: str | None = Field(default=None, max_length=200)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(max_length=128)


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(max_length=200)
    new_password: str = Field(max_length=128)


class OrgBrief(BaseModel):
    id: uuid.UUID
    name: str
    role: str


class UserOut(ORMModel):
    id: uuid.UUID
    email: str
    display_name: str


class SessionUser(UserOut):
    org: OrgBrief


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"  # noqa: S105 - OAuth token type, not a secret
    expires_in: int
    user: SessionUser


class ProfileUpdate(BaseModel):
    display_name: str = Field(min_length=1, max_length=120)
