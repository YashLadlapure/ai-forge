"""GitHub integration: org connection, project repositories, work-item links, signed webhooks."""

import hashlib
import hmac
import json
import re
import secrets
import uuid
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError

from app.core import crypto
from app.core.config import get_settings
from app.core.deps import AuthContext
from app.core.errors import AppError, bad_request, conflict, forbidden, not_found
from app.core.permissions import Perm
from app.integrations.github import GitHubClient, GitHubError
from app.models import (
    GithubConnection,
    GithubWebhookEvent,
    GitLink,
    Project,
    RepositoryLink,
    WorkItem,
)
from app.schemas.github import (
    ConnectionOut,
    GitLinkIn,
    GitLinkOut,
    RemoteRepo,
    RepoLinkIn,
    RepoLinkOut,
)
from app.services import projects as project_service
from app.services.governance import record_activity, record_audit

_KEY = re.compile(r"\b([A-Z][A-Z0-9]{1,9})-(\d{1,7})\b")


def _client(token: str) -> GitHubClient:
    return GitHubClient(token, get_settings().github_api_url)


def _need_admin(ctx: AuthContext) -> None:
    if Perm.ORG_MANAGE_MEMBERS not in ctx.perms:
        raise forbidden()


def _connection(ctx: AuthContext) -> GithubConnection | None:
    return ctx.session.scalar(
        select(GithubConnection).where(GithubConnection.organization_id == ctx.org_id)
    )


# ---- organization connection (admin) ------------------------------------------------------------
def connect(ctx: AuthContext, token: str) -> ConnectionOut:
    _need_admin(ctx)
    try:
        login = _client(token.strip()).login()
    except GitHubError as exc:
        raise bad_request(str(exc), "github_error") from None
    s = ctx.session
    row = _connection(ctx)
    enc = crypto.encrypt(token.strip())
    if row is None:
        row = GithubConnection(
            organization_id=ctx.org_id,
            account_login=login,
            token_encrypted=enc,
            created_by=ctx.user.id,
        )
        s.add(row)
    else:
        row.account_login, row.token_encrypted = login, enc
    record_audit(
        s,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action="github.connected",
        entity_type="github_connection",
        after={"account": login},
    )
    s.commit()
    s.refresh(row)
    return ConnectionOut(connected=True, account_login=login, connected_at=row.updated_at)


def connection_status(ctx: AuthContext) -> ConnectionOut:
    _need_admin(ctx)
    row = _connection(ctx)
    if row is None:
        return ConnectionOut(connected=False)
    return ConnectionOut(
        connected=True, account_login=row.account_login, connected_at=row.updated_at
    )


def disconnect(ctx: AuthContext) -> None:
    _need_admin(ctx)
    row = _connection(ctx)
    if row is None:
        raise not_found("GitHub connection")
    ctx.session.delete(row)
    record_audit(
        ctx.session,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action="github.disconnected",
        entity_type="github_connection",
    )
    ctx.session.commit()


def remote_repos(ctx: AuthContext) -> list[RemoteRepo]:
    _need_admin(ctx)
    row = _connection(ctx)
    if row is None:
        raise bad_request("Connect GitHub first", "github_not_connected")
    try:
        return [RemoteRepo(**r) for r in _client(crypto.decrypt(row.token_encrypted)).repos()]
    except GitHubError as exc:
        raise bad_request(str(exc), "github_error") from None


# ---- project repositories ------------------------------------------------------------------------
def _repo_out(r: RepositoryLink, secret: str | None = None) -> RepoLinkOut:
    return RepoLinkOut(
        id=r.id,
        repo_full_name=r.repo_full_name,
        default_branch=r.default_branch,
        url=f"https://github.com/{r.repo_full_name}",
        created_at=r.created_at,
        webhook_secret=secret,
        webhook_url=f"{get_settings().public_api_url.rstrip('/')}/api/v1/webhooks/github"
        if secret
        else None,
    )


def list_repositories(ctx: AuthContext, project_id: uuid.UUID) -> list[RepoLinkOut]:
    project_service.load(ctx, project_id)
    rows = ctx.session.scalars(
        select(RepositoryLink)
        .where(
            RepositoryLink.project_id == project_id, RepositoryLink.organization_id == ctx.org_id
        )
        .order_by(RepositoryLink.repo_full_name)
    )
    return [_repo_out(r) for r in rows]


def link_repository(ctx: AuthContext, project_id: uuid.UUID, body: RepoLinkIn) -> RepoLinkOut:
    project_service.load(ctx, project_id, Perm.PROJECT_EDIT)
    s = ctx.session
    full, branch = body.repo_full_name, body.default_branch
    conn = _connection(ctx)
    if conn is not None:  # verify the repository exists and take its real default branch
        try:
            info = _client(crypto.decrypt(conn.token_encrypted)).repo(full)
        except GitHubError as exc:
            raise bad_request(str(exc), "github_error") from None
        full, branch = info["full_name"], info["default_branch"]
    secret = secrets.token_urlsafe(32)
    row = RepositoryLink(
        organization_id=ctx.org_id,
        project_id=project_id,
        repo_full_name=full,
        default_branch=branch,
        webhook_secret_encrypted=crypto.encrypt(secret),
    )
    s.add(row)
    try:
        s.flush()
    except IntegrityError:
        s.rollback()
        raise conflict(
            "This repository is already linked to the project", "already_linked"
        ) from None
    record_activity(
        s,
        org_id=ctx.org_id,
        project_id=project_id,
        actor_id=ctx.user.id,
        verb="repo.linked",
        entity_type="repository",
        entity_id=row.id,
        summary=f"{ctx.user.display_name} linked repository {full}",
    )
    s.commit()
    return _repo_out(row, secret)


def unlink_repository(ctx: AuthContext, project_id: uuid.UUID, repo_id: uuid.UUID) -> None:
    project_service.load(ctx, project_id, Perm.PROJECT_EDIT)
    s = ctx.session
    row = _repo(ctx, project_id, repo_id)
    s.execute(delete(GitLink).where(GitLink.repository_link_id == row.id))
    s.delete(row)
    record_activity(
        s,
        org_id=ctx.org_id,
        project_id=project_id,
        actor_id=ctx.user.id,
        verb="repo.unlinked",
        entity_type="repository",
        entity_id=repo_id,
        summary=f"{ctx.user.display_name} unlinked repository {row.repo_full_name}",
    )
    s.commit()


def _repo(ctx: AuthContext, project_id: uuid.UUID, repo_id: uuid.UUID) -> RepositoryLink:
    row = ctx.session.scalar(
        select(RepositoryLink).where(
            RepositoryLink.id == repo_id,
            RepositoryLink.project_id == project_id,
            RepositoryLink.organization_id == ctx.org_id,
        )
    )
    if row is None:
        raise not_found("Repository")
    return row


# ---- work item links ------------------------------------------------------------------------------
def _item(ctx: AuthContext, project_id: uuid.UUID, item_id: uuid.UUID) -> WorkItem:
    item = ctx.session.scalar(
        select(WorkItem).where(
            WorkItem.id == item_id,
            WorkItem.project_id == project_id,
            WorkItem.organization_id == ctx.org_id,
            WorkItem.deleted_at.is_(None),
        )
    )
    if item is None:
        raise not_found("Work item")
    return item


def _link_url(repo: str, kind: str, ref: str) -> str:
    path = {"branch": "tree", "commit": "commit", "pull_request": "pull"}[kind]
    return f"https://github.com/{repo}/{path}/{ref.lstrip('#')}"


def _link_out(link: GitLink, repo_name: str) -> GitLinkOut:
    return GitLinkOut(
        id=link.id,
        repo_full_name=repo_name,
        kind=link.kind,
        ref=link.ref,
        title=link.title,
        url=link.url,
        state=link.state,
        ci_state=link.ci_state,
        source=link.source,
        updated_at=link.updated_at,
    )


def list_git_links(ctx: AuthContext, project_id: uuid.UUID, item_id: uuid.UUID) -> list[GitLinkOut]:
    project_service.load(ctx, project_id)
    _item(ctx, project_id, item_id)
    rows = ctx.session.execute(
        select(GitLink, RepositoryLink.repo_full_name)
        .join(RepositoryLink, RepositoryLink.id == GitLink.repository_link_id)
        .where(GitLink.work_item_id == item_id)
        .order_by(GitLink.created_at)
    ).all()
    return [_link_out(link, name) for link, name in rows]


def add_git_link(
    ctx: AuthContext, project_id: uuid.UUID, item_id: uuid.UUID, body: GitLinkIn
) -> GitLinkOut:
    project_service.load(ctx, project_id, Perm.WORK_EDIT)
    _item(ctx, project_id, item_id)
    repo = _repo(ctx, project_id, body.repository_id)
    ref = body.ref.lstrip("#")
    link = GitLink(
        organization_id=ctx.org_id,
        project_id=project_id,
        work_item_id=item_id,
        repository_link_id=repo.id,
        kind=body.kind,
        ref=ref,
        url=_link_url(repo.repo_full_name, body.kind, ref),
        source="manual",
    )
    ctx.session.add(link)
    try:
        ctx.session.commit()
    except IntegrityError:
        ctx.session.rollback()
        raise conflict("That link already exists", "already_linked") from None
    return _link_out(link, repo.repo_full_name)


def remove_git_link(
    ctx: AuthContext, project_id: uuid.UUID, item_id: uuid.UUID, link_id: uuid.UUID
) -> None:
    project_service.load(ctx, project_id, Perm.WORK_EDIT)
    _item(ctx, project_id, item_id)
    link = ctx.session.scalar(
        select(GitLink).where(GitLink.id == link_id, GitLink.work_item_id == item_id)
    )
    if link is None:
        raise not_found("Link")
    ctx.session.delete(link)
    ctx.session.commit()


# ---- webhook (public, authenticated by signature) -------------------------------------------------
class WebhookRejected(AppError):
    def __init__(self) -> None:
        # One answer for every failure so the endpoint does not reveal which repositories exist.
        super().__init__(401, "invalid_signature", "Invalid webhook signature")


def _signature_ok(secret: str, body: bytes, header: str) -> bool:
    expected = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header)


def _upsert(
    s: Any, repo: RepositoryLink, item: WorkItem, kind: str, ref: str, **fields: str
) -> None:
    link = s.scalar(
        select(GitLink).where(
            GitLink.work_item_id == item.id,
            GitLink.repository_link_id == repo.id,
            GitLink.kind == kind,
            GitLink.ref == ref,
        )
    )
    if link is None:
        link = GitLink(
            organization_id=repo.organization_id,
            project_id=repo.project_id,
            work_item_id=item.id,
            repository_link_id=repo.id,
            kind=kind,
            ref=ref,
            source="webhook",
        )
        s.add(link)
    for k, v in fields.items():
        setattr(link, k, v[:500] if v else "")


def _items_for(s: Any, project: Project, text: str) -> list[WorkItem]:
    numbers = {int(n) for key, n in _KEY.findall(text) if key == project.key}
    if not numbers:
        return []
    return list(
        s.scalars(
            select(WorkItem).where(
                WorkItem.project_id == project.id,
                WorkItem.number.in_(numbers),
                WorkItem.deleted_at.is_(None),
            )
        )
    )


def _on_pull_request(s: Any, repo: RepositoryLink, project: Project, p: dict[str, Any]) -> int:
    pr = p.get("pull_request") or {}
    head = pr.get("head") or {}
    text = " ".join([str(pr.get("title", "")), str(head.get("ref", "")), str(pr.get("body") or "")])
    state = "merged" if pr.get("merged") else str(pr.get("state", ""))
    items = _items_for(s, project, text)
    for item in items:
        _upsert(
            s,
            repo,
            item,
            "pull_request",
            str(pr.get("number")),
            title=str(pr.get("title", "")),
            url=str(pr.get("html_url", "")),
            state=state,
            head_sha=str(head.get("sha", "")),
        )
        if state == "merged":
            record_activity(
                s,
                org_id=repo.organization_id,
                project_id=repo.project_id,
                actor_id=None,
                verb="git.pr_merged",
                entity_type="work_item",
                entity_id=item.id,
                summary=f"Pull request #{pr.get('number')} for {project.key}-{item.number} was merged",
            )
    return len(items)


def _on_push(s: Any, repo: RepositoryLink, project: Project, p: dict[str, Any]) -> int:
    n = 0
    branch = str(p.get("ref", "")).removeprefix("refs/heads/")
    for item in _items_for(s, project, branch):
        _upsert(
            s, repo, item, "branch", branch, url=_link_url(repo.repo_full_name, "branch", branch)
        )
        n += 1
    for c in (p.get("commits") or [])[:50]:
        msg = str(c.get("message", ""))
        for item in _items_for(s, project, msg):
            _upsert(
                s,
                repo,
                item,
                "commit",
                str(c.get("id", ""))[:40],
                title=msg.splitlines()[0] if msg else "",
                url=str(c.get("url", "")),
            )
            n += 1
    return n


def _on_check_run(s: Any, repo: RepositoryLink, p: dict[str, Any]) -> int:
    run = p.get("check_run") or {}
    sha = str(run.get("head_sha", ""))
    if not sha:
        return 0
    concl = run.get("conclusion")
    state = (
        "pending"
        if run.get("status") != "completed"
        else "success"
        if concl in ("success", "neutral", "skipped")
        else "failure"
    )
    links = s.scalars(
        select(GitLink).where(GitLink.repository_link_id == repo.id, GitLink.head_sha == sha)
    ).all()
    for ln in links:
        ln.ci_state = state
    return len(links)


def handle_webhook(
    session: Any, body: bytes, delivery: str | None, event: str | None, signature: str | None
) -> dict[str, Any]:
    if not delivery or not event or not signature:
        raise WebhookRejected()
    try:
        payload = json.loads(body)
        repo_name = str(payload["repository"]["full_name"])
    except (ValueError, KeyError, TypeError):
        raise WebhookRejected() from None
    s = session
    candidates = s.scalars(
        select(RepositoryLink).where(func.lower(RepositoryLink.repo_full_name) == repo_name.lower())
    ).all()
    valid = [
        r
        for r in candidates
        if _signature_ok(crypto.decrypt(r.webhook_secret_encrypted), body, signature)
    ]
    if not valid:
        raise WebhookRejected()
    if s.scalar(select(GithubWebhookEvent.id).where(GithubWebhookEvent.delivery_id == delivery)):
        return {"status": "duplicate"}
    matched = 0
    for repo in valid:
        project = s.get(Project, repo.project_id)
        if project is None:
            continue
        if event == "pull_request":
            matched += _on_pull_request(s, repo, project, payload)
        elif event == "push":
            matched += _on_push(s, repo, project, payload)
        elif event == "check_run":
            matched += _on_check_run(s, repo, payload)
    s.add(
        GithubWebhookEvent(
            delivery_id=delivery[:80],
            event=event[:40],
            repo_full_name=repo_name[:200],
            matched_items=matched,
        )
    )
    try:
        s.commit()
    except IntegrityError:  # a parallel redelivery won the race
        s.rollback()
        return {"status": "duplicate"}
    return {"status": "ok", "matched": matched}
