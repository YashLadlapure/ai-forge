import hashlib
import hmac
import json
from typing import Any

import httpx
import pytest

from app.core import crypto
from app.integrations import github as gh
from app.services import github as gh_service
from tests.conftest import Account, invite_and_join, make_project
from tests.test_ai import _join as join_role


def _u(pid: str, tail: str = "") -> str:
    return f"/api/v1/projects/{pid}{tail}"


@pytest.fixture
def fake_github(monkeypatch: pytest.MonkeyPatch) -> list[httpx.Request]:
    """Replace GitHub with a canned server and record the requests it received."""
    seen: list[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        if req.headers["authorization"] != "Bearer ghp_goodtoken0000":
            return httpx.Response(401, json={"message": "Bad credentials"})
        if req.url.path == "/user":
            return httpx.Response(200, json={"login": "octo"})
        if req.url.path == "/user/repos":
            return httpx.Response(
                200, json=[{"full_name": "octo/shop", "default_branch": "trunk", "private": True}]
            )
        if req.url.path == "/repos/octo/shop":
            return httpx.Response(200, json={"full_name": "octo/shop", "default_branch": "trunk"})
        return httpx.Response(404, json={})

    transport = httpx.MockTransport(handler)
    monkeypatch.setattr(
        gh_service,
        "_client",
        lambda token: gh.GitHubClient(token, "https://api.github.test", transport=transport),
    )
    return seen


def _sign(secret: str, body: bytes) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def _setup(admin: Account) -> tuple[str, dict[str, Any], dict[str, Any]]:
    pid = str(make_project(admin)["id"])
    link = admin.client.post(
        _u(pid, "/repositories"), json={"repo_full_name": "octo/shop"}, headers=admin.h
    )
    assert link.status_code == 201, link.text
    item = admin.client.post(
        _u(pid, "/work-items"), json={"type": "task", "title": "Card form"}, headers=admin.h
    ).json()
    return pid, link.json(), item


def _post_hook(
    admin: Account, secret: str, event: str, payload: dict[str, Any], delivery: str = "d-1"
) -> httpx.Response:
    body = json.dumps(payload).encode()
    return admin.client.post(
        "/api/v1/webhooks/github",
        content=body,
        headers={
            "X-GitHub-Event": event,
            "X-GitHub-Delivery": delivery,
            "X-Hub-Signature-256": _sign(secret, body),
            "Content-Type": "application/json",
        },
    )


def test_connect_is_admin_only_and_the_token_is_never_returned_or_stored_plain(
    admin: Account, fake_github: list[httpx.Request]
) -> None:
    member = invite_and_join(admin, "plain@acme.io")
    assert (
        member.client.put(
            "/api/v1/integrations/github", json={"token": "ghp_goodtoken0000"}, headers=member.h
        ).status_code
        == 403
    )
    bad = admin.client.put(
        "/api/v1/integrations/github", json={"token": "ghp_wrongtoken000"}, headers=admin.h
    )
    assert bad.status_code == 400 and "rejected" in bad.json()["error"]["message"]
    ok = admin.client.put(
        "/api/v1/integrations/github", json={"token": "ghp_goodtoken0000"}, headers=admin.h
    )
    assert ok.status_code == 200 and ok.json()["account_login"] == "octo"
    assert "ghp_" not in ok.text
    status = admin.client.get("/api/v1/integrations/github", headers=admin.h).json()
    assert status["connected"] is True and "token" not in json.dumps(status)
    repos = admin.client.get("/api/v1/integrations/github/repos", headers=admin.h).json()
    assert repos[0]["full_name"] == "octo/shop"
    assert admin.client.delete("/api/v1/integrations/github", headers=admin.h).status_code == 204
    assert (
        admin.client.get("/api/v1/integrations/github", headers=admin.h).json()["connected"]
        is False
    )
    assert crypto.decrypt(crypto.encrypt("x")) == "x" and "x" != crypto.encrypt("x")


def test_linking_a_repository_verifies_it_and_shows_the_secret_once(
    admin: Account, fake_github: list[httpx.Request]
) -> None:
    admin.client.put(
        "/api/v1/integrations/github", json={"token": "ghp_goodtoken0000"}, headers=admin.h
    )
    pid = str(make_project(admin)["id"])
    r = admin.client.post(
        _u(pid, "/repositories"), json={"repo_full_name": "octo/shop"}, headers=admin.h
    )
    assert r.status_code == 201 and r.json()["default_branch"] == "trunk"
    assert len(r.json()["webhook_secret"]) >= 32 and r.json()["webhook_url"].endswith(
        "/webhooks/github"
    )
    missing = admin.client.post(
        _u(pid, "/repositories"), json={"repo_full_name": "octo/ghost"}, headers=admin.h
    )
    assert missing.status_code == 400
    assert (
        admin.client.post(
            _u(pid, "/repositories"), json={"repo_full_name": "octo/shop"}, headers=admin.h
        ).status_code
        == 409
    )
    again = admin.client.get(_u(pid, "/repositories"), headers=admin.h).json()
    assert again[0]["webhook_secret"] is None  # never shown again
    assert (
        admin.client.post(
            _u(pid, "/repositories"), json={"repo_full_name": "not a repo"}, headers=admin.h
        ).status_code
        == 422
    )
    dev = join_role(admin, pid, "developer")
    assert (
        dev.client.post(
            _u(pid, "/repositories"), json={"repo_full_name": "a/b"}, headers=dev.h
        ).status_code
        == 403
    )


def test_manual_git_links(admin: Account) -> None:
    pid, repo, item = _setup(admin)
    r = admin.client.post(
        _u(pid, f"/work-items/{item['id']}/git-links"),
        json={"repository_id": repo["id"], "kind": "pull_request", "ref": "#12"},
        headers=admin.h,
    )
    assert r.status_code == 201 and r.json()["url"] == "https://github.com/octo/shop/pull/12"
    assert (
        admin.client.post(
            _u(pid, f"/work-items/{item['id']}/git-links"),
            json={"repository_id": repo["id"], "kind": "pull_request", "ref": "12"},
            headers=admin.h,
        ).status_code
        == 409
    )
    listed = admin.client.get(
        _u(pid, f"/work-items/{item['id']}/git-links"), headers=admin.h
    ).json()
    assert [(x["kind"], x["ref"]) for x in listed] == [("pull_request", "12")]
    viewer = join_role(admin, pid, "viewer")
    assert (
        viewer.client.get(
            _u(pid, f"/work-items/{item['id']}/git-links"), headers=viewer.h
        ).status_code
        == 200
    )
    assert (
        viewer.client.post(
            _u(pid, f"/work-items/{item['id']}/git-links"),
            json={"repository_id": repo["id"], "kind": "branch", "ref": "x"},
            headers=viewer.h,
        ).status_code
        == 403
    )
    assert (
        admin.client.delete(
            _u(pid, f"/work-items/{item['id']}/git-links/{listed[0]['id']}"), headers=admin.h
        ).status_code
        == 204
    )


def test_webhook_rejects_bad_signatures_and_unknown_repositories_identically(
    admin: Account,
) -> None:
    pid, repo, _ = _setup(admin)
    payload = {"repository": {"full_name": "octo/shop"}, "zen": "x"}
    wrong = _post_hook(admin, "not-the-secret", "ping", payload)
    unknown = _post_hook(
        admin, repo["webhook_secret"], "ping", {"repository": {"full_name": "octo/other"}}
    )
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json()["error"]["code"] == unknown.json()["error"]["code"] == "invalid_signature"
    assert admin.client.post("/api/v1/webhooks/github", content=b"{}").status_code == 401
    assert _post_hook(admin, repo["webhook_secret"], "ping", payload).status_code == 200


def test_pull_request_event_links_by_key_updates_state_and_ci(admin: Account) -> None:
    pid, repo, item = _setup(admin)
    sec = repo["webhook_secret"]
    pr = {
        "number": 7,
        "title": "BOOK-1: add card form",
        "state": "open",
        "merged": False,
        "html_url": "https://github.com/octo/shop/pull/7",
        "body": "",
        "head": {"ref": "feature/card", "sha": "abc123"},
    }
    r = _post_hook(
        admin,
        sec,
        "pull_request",
        {"action": "opened", "repository": {"full_name": "octo/shop"}, "pull_request": pr},
        "d-pr1",
    )
    assert r.json() == {"status": "ok", "matched": 1}
    links = admin.client.get(_u(pid, f"/work-items/{item['id']}/git-links"), headers=admin.h).json()
    assert (
        links[0]["state"] == "open"
        and links[0]["source"] == "webhook"
        and links[0]["ci_state"] == ""
    )

    check = {
        "repository": {"full_name": "octo/shop"},
        "check_run": {"head_sha": "abc123", "status": "completed", "conclusion": "failure"},
    }
    _post_hook(admin, sec, "check_run", check, "d-ci1")
    assert (
        admin.client.get(_u(pid, f"/work-items/{item['id']}/git-links"), headers=admin.h).json()[0][
            "ci_state"
        ]
        == "failure"
    )

    merged = {**pr, "state": "closed", "merged": True}
    _post_hook(
        admin,
        sec,
        "pull_request",
        {"action": "closed", "repository": {"full_name": "octo/shop"}, "pull_request": merged},
        "d-pr2",
    )
    links = admin.client.get(_u(pid, f"/work-items/{item['id']}/git-links"), headers=admin.h).json()
    assert len(links) == 1 and links[0]["state"] == "merged"
    feed = admin.client.get(_u(pid, "/activity"), headers=admin.h).json()
    assert any("was merged" in a["summary"] for a in feed["items"])


def test_redelivery_is_ignored_and_other_projects_keys_do_not_match(admin: Account) -> None:
    pid, repo, item = _setup(admin)
    push = {
        "ref": "refs/heads/BOOK-1-card",
        "repository": {"full_name": "octo/shop"},
        "commits": [{"id": "f" * 40, "message": "OTHER-1 not ours\n\nBOOK-1 wire it", "url": "u"}],
    }
    first = _post_hook(admin, repo["webhook_secret"], "push", push, "d-push")
    assert first.json()["matched"] == 2  # the branch and the one commit that names BOOK-1
    assert _post_hook(admin, repo["webhook_secret"], "push", push, "d-push").json() == {
        "status": "duplicate"
    }
    links = admin.client.get(_u(pid, f"/work-items/{item['id']}/git-links"), headers=admin.h).json()
    assert sorted(x["kind"] for x in links) == ["branch", "commit"]


def test_unlinking_a_repository_removes_its_links(admin: Account) -> None:
    pid, repo, item = _setup(admin)
    admin.client.post(
        _u(pid, f"/work-items/{item['id']}/git-links"),
        json={"repository_id": repo["id"], "kind": "branch", "ref": "x"},
        headers=admin.h,
    )
    assert (
        admin.client.delete(_u(pid, f"/repositories/{repo['id']}"), headers=admin.h).status_code
        == 204
    )
    assert (
        admin.client.get(_u(pid, f"/work-items/{item['id']}/git-links"), headers=admin.h).json()
        == []
    )
    assert (
        _post_hook(
            admin, repo["webhook_secret"], "ping", {"repository": {"full_name": "octo/shop"}}
        ).status_code
        == 401
    )
