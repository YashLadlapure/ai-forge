from fastapi.testclient import TestClient

from tests.conftest import Account, invite_and_join, make_project, register


def test_invitation_flow_and_email_binding(client: TestClient, admin: Account) -> None:
    r = client.post("/api/v1/org/invitations", headers=admin.h, json={"email": "new@acme.io"})
    token = r.json()["invite_token"]
    # The token only works for the invited email address.
    wrong = client.post(
        "/api/v1/auth/register",
        json={
            "email": "someone-else@acme.io",
            "password": "correct-horse-battery",
            "display_name": "x",
            "invite_token": token,
        },
    )
    assert wrong.status_code == 400
    joined = register(client, "new@acme.io", org=None, invite=token)
    assert joined.org_id == admin.org_id
    me = client.get("/api/v1/me", headers=joined.h).json()
    assert me["org"]["role"] == "org_member"
    # Single use.
    again = client.post(
        "/api/v1/auth/register",
        json={
            "email": "new@acme.io",
            "password": "correct-horse-battery",
            "display_name": "x",
            "invite_token": token,
        },
    )
    assert again.status_code in (400, 409)


def test_admin_only_endpoints(client: TestClient, admin: Account) -> None:
    member = invite_and_join(admin, "m@acme.io")
    for method, url in (("get", "/api/v1/org/members"), ("get", "/api/v1/org/audit-logs")):
        assert getattr(client, method)(url, headers=member.h).status_code == 403
    assert (
        client.post(
            "/api/v1/org/invitations", headers=member.h, json={"email": "z@acme.io"}
        ).status_code
        == 403
    )
    assert client.get("/api/v1/org/members", headers=admin.h).status_code == 200


def test_last_admin_protected(client: TestClient, admin: Account) -> None:
    r = client.patch(
        f"/api/v1/org/members/{admin.user_id}", headers=admin.h, json={"org_role": "org_member"}
    )
    assert r.status_code == 400 and r.json()["error"]["code"] == "last_admin"
    assert client.delete(f"/api/v1/org/members/{admin.user_id}", headers=admin.h).status_code == 400


def test_removed_member_loses_access(client: TestClient, admin: Account) -> None:
    member = invite_and_join(admin, "gone@acme.io")
    p = make_project(admin)
    client.post(
        f"/api/v1/projects/{p['id']}/members",
        headers=admin.h,
        json={"user_id": member.user_id, "roles": ["viewer"]},
    )
    assert (
        client.delete(f"/api/v1/org/members/{member.user_id}", headers=admin.h).status_code == 204
    )
    assert (
        client.get("/api/v1/projects", headers=member.h).status_code == 401
    )  # token no longer valid for org


def test_audit_log_records_sensitive_actions_without_secrets(
    client: TestClient, admin: Account
) -> None:
    make_project(admin)
    client.post("/api/v1/org/invitations", headers=admin.h, json={"email": "aud@acme.io"})
    r = client.get("/api/v1/org/audit-logs?page_size=100", headers=admin.h).json()
    actions = {a["action"] for a in r["items"]}
    assert {"auth.register", "project.created", "org.invite_created"} <= actions
    text = client.get("/api/v1/org/audit-logs?page_size=100", headers=admin.h).text.lower()
    assert "password" not in text and "invite_token" not in text
    assert all(a["request_id"] for a in r["items"])


def test_error_shape_and_security_headers(client: TestClient) -> None:
    r = client.get("/api/v1/projects")
    body = r.json()["error"]
    assert body["code"] == "unauthorized" and body["request_id"]
    assert r.headers["x-content-type-options"] == "nosniff"
    v = client.post(
        "/api/v1/auth/login", json={"email": "not-an-email", "password": "secret-value-1"}
    )
    assert v.status_code == 422
    assert "secret-value-1" not in v.text  # submitted values are never echoed back


def test_health_and_request_size_limit(client: TestClient) -> None:
    assert client.get("/health/live").json() == {"status": "ok"}
    big = client.post(
        "/api/v1/auth/login",
        content=b"x",
        headers={"content-length": "99999999", "content-type": "application/json"},
    )
    assert big.status_code == 413
