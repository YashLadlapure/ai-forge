"""Test fixtures.

Fast unit/API tests run on in-memory SQLite. Set AIFORGE_TEST_DB_URL to a PostgreSQL URL to run
the same suite against PostgreSQL (the target database); tables are created once per run and emptied after each test.
"""

import os
import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

os.environ.setdefault("AIFORGE_ENV", "test")

from app.core.db import get_session, make_engine  # noqa: E402
from app.core.ratelimit import reset_rate_limits  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import Base  # noqa: E402

PASSWORD = "correct-horse-battery"


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    # One engine (and connection pool) for the whole run: opening a new PostgreSQL connection for
    # every test is slow and unreliable through Docker Desktop's port proxy on Windows.
    url = os.environ.get("AIFORGE_TEST_DB_URL", "sqlite+pysqlite:///:memory:")
    eng = make_engine(url)
    if eng.dialect.name == "postgresql":
        with eng.begin() as conn:
            conn.exec_driver_sql("CREATE EXTENSION IF NOT EXISTS vector")
    Base.metadata.drop_all(eng)
    Base.metadata.create_all(eng)
    yield eng
    Base.metadata.drop_all(eng)
    eng.dispose()


@pytest.fixture
def client(engine: Engine) -> Iterator[TestClient]:
    factory = sessionmaker(engine, expire_on_commit=False)

    def override() -> Iterator[Session]:
        with factory() as session:
            yield session

    app = create_app()
    app.dependency_overrides[get_session] = override
    app.state.session_factory = lambda: factory  # background agent runs use the test engine
    reset_rate_limits()
    with TestClient(app, base_url="http://localhost") as c:
        yield c
    # Clearing rows is far cheaper than dropping and recreating tables on every test.
    with engine.begin() as conn:
        for table in reversed(Base.metadata.sorted_tables):
            conn.execute(table.delete())


class Account:
    def __init__(
        self, client: TestClient, email: str, token: str, user_id: str, org_id: str
    ) -> None:
        self.client = client
        self.email = email
        self.token = token
        self.user_id = user_id
        self.org_id = org_id

    @property
    def h(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"}


def register(
    client: TestClient, email: str, org: str | None = "Acme", invite: str | None = None
) -> Account:
    body: dict[str, object] = {
        "email": email,
        "password": PASSWORD,
        "display_name": email.split("@")[0],
    }
    if org:
        body["organization_name"] = org
    if invite:
        body["invite_token"] = invite
    r = client.post("/api/v1/auth/register", json=body)
    assert r.status_code == 201, r.text
    data = r.json()
    return Account(
        client, email, data["access_token"], data["user"]["id"], data["user"]["org"]["id"]
    )


def make_project(acc: Account, key: str = "BOOK", **extra: object) -> dict[str, object]:
    body = {"key": key, "name": f"Project {key}", "methodology": "agile_scrum", **extra}
    r = acc.client.post("/api/v1/projects", json=body, headers=acc.h)
    assert r.status_code == 201, r.text
    return r.json()  # type: ignore[no-any-return]


def invite_and_join(admin: Account, email: str, role: str = "org_member") -> Account:
    r = admin.client.post(
        "/api/v1/org/invitations", json={"email": email, "org_role": role}, headers=admin.h
    )
    assert r.status_code == 201, r.text
    return register(admin.client, email, org=None, invite=r.json()["invite_token"])


@pytest.fixture
def admin(client: TestClient) -> Account:
    return register(client, f"admin-{uuid.uuid4().hex[:6]}@acme.io")
