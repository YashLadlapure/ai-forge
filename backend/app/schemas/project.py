import re
import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.models.project import METHODOLOGIES

Status = Literal["planning", "active", "on_hold", "completed", "archived"]
Health = Literal["unknown", "on_track", "at_risk", "off_track"]
Methodology = Literal[
    "agile_scrum", "waterfall", "iterative", "incremental", "v_model", "spiral", "hybrid"
]
assert set(Methodology.__args__) == set(METHODOLOGIES)  # type: ignore[attr-defined]

_KEY_RE = re.compile(r"^[A-Z][A-Z0-9]{1,9}$")


class MemberInput(BaseModel):
    user_id: uuid.UUID
    roles: list[str] = Field(min_length=1)


class ProjectCreate(BaseModel):
    key: str
    name: str = Field(min_length=2, max_length=200)
    description: str = Field(default="", max_length=5000)
    objectives: str = Field(default="", max_length=20000)
    scope: str = Field(default="", max_length=20000)
    methodology: Methodology
    start_date: date | None = None
    target_date: date | None = None
    members: list[MemberInput] = Field(default_factory=list)

    @field_validator("key")
    @classmethod
    def _key(cls, v: str) -> str:
        v = v.strip().upper()
        if not _KEY_RE.match(v):
            raise ValueError(
                "Key must be 2-10 characters: capital letters and digits, starting with a letter"
            )
        return v


class ProjectUpdate(BaseModel):
    row_version: int
    name: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    objectives: str | None = Field(default=None, max_length=20000)
    scope: str | None = Field(default=None, max_length=20000)
    status: Status | None = None
    health: Health | None = None
    start_date: date | None = None
    target_date: date | None = None


class Capabilities(BaseModel):
    can_edit: bool
    can_manage_members: bool


class ProjectOut(BaseModel):
    id: uuid.UUID
    key: str
    name: str
    description: str
    objectives: str
    scope: str
    status: str
    health: str
    methodology: str
    start_date: date | None
    target_date: date | None
    is_delayed: bool
    row_version: int
    member_count: int
    created_at: datetime
    updated_at: datetime
    my_roles: list[str]
    capabilities: Capabilities


class ProjectMemberOut(BaseModel):
    user_id: uuid.UUID
    email: str
    display_name: str
    roles: list[str]


class MemberAdd(BaseModel):
    user_id: uuid.UUID
    roles: list[str] = Field(min_length=1)


class MemberRolesUpdate(BaseModel):
    roles: list[str] = Field(min_length=1)


class MethodologyOut(BaseModel):
    key: str
    name: str
    description: str
