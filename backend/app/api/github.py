"""GitHub routes. The webhook is public and authenticated only by its HMAC signature."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Header, Request
from starlette.concurrency import run_in_threadpool

from app.core.deps import Auth, DbSession
from app.schemas.github import (
    ConnectIn,
    ConnectionOut,
    GitLinkIn,
    GitLinkOut,
    RemoteRepo,
    RepoLinkIn,
    RepoLinkOut,
)
from app.services import github

router = APIRouter(tags=["github"])
P = "/projects/{project_id}"


@router.get("/integrations/github", response_model=ConnectionOut)
def get_connection(ctx: Auth) -> ConnectionOut:
    return github.connection_status(ctx)


@router.put("/integrations/github", response_model=ConnectionOut)
def connect(body: ConnectIn, ctx: Auth) -> ConnectionOut:
    return github.connect(ctx, body.token)


@router.delete("/integrations/github", status_code=204)
def disconnect(ctx: Auth) -> None:
    github.disconnect(ctx)


@router.get("/integrations/github/repos", response_model=list[RemoteRepo])
def remote_repos(ctx: Auth) -> list[RemoteRepo]:
    return github.remote_repos(ctx)


@router.get(f"{P}/repositories", response_model=list[RepoLinkOut])
def list_repositories(project_id: uuid.UUID, ctx: Auth) -> list[RepoLinkOut]:
    return github.list_repositories(ctx, project_id)


@router.post(f"{P}/repositories", response_model=RepoLinkOut, status_code=201)
def link_repository(project_id: uuid.UUID, body: RepoLinkIn, ctx: Auth) -> RepoLinkOut:
    return github.link_repository(ctx, project_id, body)


@router.delete(f"{P}/repositories/{{repo_id}}", status_code=204)
def unlink_repository(project_id: uuid.UUID, repo_id: uuid.UUID, ctx: Auth) -> None:
    github.unlink_repository(ctx, project_id, repo_id)


@router.get(f"{P}/work-items/{{item_id}}/git-links", response_model=list[GitLinkOut])
def list_git_links(project_id: uuid.UUID, item_id: uuid.UUID, ctx: Auth) -> list[GitLinkOut]:
    return github.list_git_links(ctx, project_id, item_id)


@router.post(f"{P}/work-items/{{item_id}}/git-links", response_model=GitLinkOut, status_code=201)
def add_git_link(
    project_id: uuid.UUID, item_id: uuid.UUID, body: GitLinkIn, ctx: Auth
) -> GitLinkOut:
    return github.add_git_link(ctx, project_id, item_id, body)


@router.delete(f"{P}/work-items/{{item_id}}/git-links/{{link_id}}", status_code=204)
def remove_git_link(
    project_id: uuid.UUID, item_id: uuid.UUID, link_id: uuid.UUID, ctx: Auth
) -> None:
    github.remove_git_link(ctx, project_id, item_id, link_id)


@router.post("/webhooks/github")
async def webhook(
    request: Request,
    session: DbSession,
    x_github_delivery: Annotated[str | None, Header()] = None,
    x_github_event: Annotated[str | None, Header()] = None,
    x_hub_signature_256: Annotated[str | None, Header()] = None,
) -> dict[str, object]:
    body = await request.body()
    return await run_in_threadpool(
        github.handle_webhook, session, body, x_github_delivery, x_github_event, x_hub_signature_256
    )
