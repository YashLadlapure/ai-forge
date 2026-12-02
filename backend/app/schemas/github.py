import re
import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

REPO_RE = re.compile(r"^[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}$")


class ConnectIn(BaseModel):
    token: str = Field(min_length=10, max_length=400)


class ConnectionOut(BaseModel):
    connected: bool
    account_login: str | None = None
    connected_at: datetime | None = None


class RemoteRepo(BaseModel):
    full_name: str
    default_branch: str
    private: bool


class RepoLinkIn(BaseModel):
    repo_full_name: str
    default_branch: str = Field(default="main", max_length=200)

    @field_validator("repo_full_name")
    @classmethod
    def _shape(cls, v: str) -> str:
        v = v.strip()
        if not REPO_RE.match(v):
            raise ValueError("Use the form owner/name")
        return v


class RepoLinkOut(BaseModel):
    id: uuid.UUID
    repo_full_name: str
    default_branch: str
    url: str
    created_at: datetime
    # Shown once, when the link is created. Paste it into the repository's webhook settings.
    webhook_secret: str | None = None
    webhook_url: str | None = None


class GitLinkIn(BaseModel):
    repository_id: uuid.UUID
    kind: Literal["branch", "commit", "pull_request"]
    ref: str = Field(min_length=1, max_length=200, pattern=r"^[\w./#@+-]+$")


class GitLinkOut(BaseModel):
    id: uuid.UUID
    repo_full_name: str
    kind: str
    ref: str
    title: str
    url: str
    state: str
    ci_state: str
    source: str
    updated_at: datetime
