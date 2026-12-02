from fastapi.testclient import TestClient

from tests.conftest import PASSWORD, register


def test_register_login_me(client: TestClient) -> None:
    acc = register(client, "ana@acme.io")
    r = client.get("/api/v1/me", headers=acc.h)
    assert r.status_code == 200
    assert r.json()["org"]["role"] == "org_admin"
    login = client.post("/api/v1/auth/login", json={"email": "ANA@acme.io", "password": PASSWORD})
    assert login.status_code == 200
    assert "aiforge_refresh" in login.cookies


def test_password_is_hashed_with_argon2id(client: TestClient) -> None:
    from sqlalchemy import select

    from app.core.db import get_session
    from app.models import User

    register(client, "hash@acme.io")
    session = next(client.app.dependency_overrides[get_session]())  # type: ignore[attr-defined]
    stored = session.scalar(select(User.password_hash))
    assert stored.startswith("$argon2id$")


def test_weak_and_duplicate_registration(client: TestClient) -> None:
    r = client.post(
        "/api/v1/auth/register",
        json={
            "email": "w@acme.io",
            "password": "short",
            "display_name": "w",
            "organization_name": "Org",
        },
    )
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "weak_password"
    register(client, "dup@acme.io")
    r = client.post(
        "/api/v1/auth/register",
        json={
            "email": "dup@acme.io",
            "password": PASSWORD,
            "display_name": "d",
            "organization_name": "Org",
        },
    )
    assert r.status_code == 409


def test_wrong_password_is_generic_and_locks_account(client: TestClient) -> None:
    register(client, "lock@acme.io")
    for _ in range(5):
        r = client.post(
            "/api/v1/auth/login", json={"email": "lock@acme.io", "password": "wrong-password-x"}
        )
        assert r.status_code == 401
        assert r.json()["error"]["code"] == "invalid_credentials"
    r = client.post("/api/v1/auth/login", json={"email": "lock@acme.io", "password": PASSWORD})
    assert r.status_code == 429  # locked even with the right password
    unknown = client.post(
        "/api/v1/auth/login", json={"email": "nobody@acme.io", "password": "whatever-123456"}
    )
    assert unknown.status_code == 401 and unknown.json()["error"]["code"] == "invalid_credentials"


def test_refresh_rotates_and_reuse_revokes_family(client: TestClient) -> None:
    register(client, "rot@acme.io")
    first = client.cookies.get("aiforge_refresh", path="/api/v1/auth")
    assert first
    r = client.post("/api/v1/auth/refresh")
    assert r.status_code == 200
    second = client.cookies.get("aiforge_refresh", path="/api/v1/auth")
    assert second and second != first
    # Replaying the old (rotated) token must fail and burn the whole family.
    client.cookies.set("aiforge_refresh", first, path="/api/v1/auth")
    assert client.post("/api/v1/auth/refresh").status_code == 401
    client.cookies.set("aiforge_refresh", second, path="/api/v1/auth")
    assert client.post("/api/v1/auth/refresh").status_code == 401


def test_logout_revokes_refresh(client: TestClient) -> None:
    register(client, "out@acme.io")
    token = client.cookies.get("aiforge_refresh", path="/api/v1/auth")
    assert client.post("/api/v1/auth/logout").status_code == 204
    client.cookies.set("aiforge_refresh", token, path="/api/v1/auth")
    assert client.post("/api/v1/auth/refresh").status_code == 401


def test_protected_routes_require_valid_token(client: TestClient) -> None:
    assert client.get("/api/v1/projects").status_code == 401
    assert (
        client.get("/api/v1/projects", headers={"Authorization": "Bearer nope"}).status_code == 401
    )


def test_forgot_password_does_not_reveal_accounts(client: TestClient) -> None:
    register(client, "real@acme.io")
    a = client.post("/api/v1/auth/forgot-password", json={"email": "real@acme.io"})
    b = client.post("/api/v1/auth/forgot-password", json={"email": "ghost@acme.io"})
    assert a.status_code == b.status_code == 202
    assert a.json() == b.json()


def test_reset_password_flow(client: TestClient) -> None:
    from sqlalchemy import select

    from app.core.db import get_session
    from app.core.security import hash_token, new_opaque_token
    from app.models import PasswordResetToken, User

    register(client, "reset@acme.io")
    session = next(client.app.dependency_overrides[get_session]())  # type: ignore[attr-defined]
    user = session.scalar(select(User))
    raw = new_opaque_token()
    from datetime import UTC, datetime, timedelta

    session.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=hash_token(raw),
            expires_at=datetime.now(UTC) + timedelta(minutes=5),
        )
    )
    session.commit()
    r = client.post(
        "/api/v1/auth/reset-password", json={"token": raw, "new_password": "brand-new-password-1"}
    )
    assert r.status_code == 204
    assert (
        client.post(
            "/api/v1/auth/reset-password",
            json={"token": raw, "new_password": "another-password-22"},
        ).status_code
        == 400
    )  # single use
    ok = client.post(
        "/api/v1/auth/login", json={"email": "reset@acme.io", "password": "brand-new-password-1"}
    )
    assert ok.status_code == 200


def test_rate_limit_on_auth_endpoints(client: TestClient) -> None:
    last = 0
    for _ in range(25):
        last = client.post(
            "/api/v1/auth/login", json={"email": "x@acme.io", "password": "whatever-123456"}
        ).status_code
    assert last == 429
