from datetime import date, timedelta

from fastapi.testclient import TestClient

from tests.conftest import Account, invite_and_join, make_project, register


def test_create_list_get_project(client: TestClient, admin: Account) -> None:
    p = make_project(admin, "BOOK", objectives="Sell books", scope="Web store")
    assert p["my_roles"] == ["project_manager"]
    assert p["capabilities"] == {"can_edit": True, "can_manage_members": True}
    r = client.get("/api/v1/projects", headers=admin.h)
    assert r.json()["total"] == 1
    assert (
        client.get(f"/api/v1/projects/{p['id']}", headers=admin.h).json()["objectives"]
        == "Sell books"
    )


def test_project_key_validation_and_uniqueness(client: TestClient, admin: Account) -> None:
    bad = client.post(
        "/api/v1/projects",
        headers=admin.h,
        json={"key": "1bad", "name": "Nope", "methodology": "waterfall"},
    )
    assert bad.status_code == 422
    make_project(admin, "DUP")
    again = client.post(
        "/api/v1/projects",
        headers=admin.h,
        json={"key": "dup", "name": "Other", "methodology": "waterfall"},
    )
    assert again.status_code == 409


def test_search_filter_sort_pagination(client: TestClient, admin: Account) -> None:
    for key, meth in (("AAA", "waterfall"), ("BBB", "agile_scrum"), ("CCC", "agile_scrum")):
        make_project(admin, key, methodology=meth)
    r = client.get(
        "/api/v1/projects?methodology=agile_scrum&sort=name&page_size=1", headers=admin.h
    )
    body = r.json()
    assert body["total"] == 2 and len(body["items"]) == 1 and body["items"][0]["key"] == "BBB"
    assert client.get("/api/v1/projects?q=ccc", headers=admin.h).json()["total"] == 1
    assert client.get("/api/v1/projects?sort=evil", headers=admin.h).status_code == 422


def test_optimistic_concurrency(client: TestClient, admin: Account) -> None:
    p = make_project(admin)
    ok = client.patch(
        f"/api/v1/projects/{p['id']}", headers=admin.h, json={"row_version": 1, "objectives": "v2"}
    )
    assert ok.status_code == 200 and ok.json()["row_version"] == 2
    stale = client.patch(
        f"/api/v1/projects/{p['id']}",
        headers=admin.h,
        json={"row_version": 1, "objectives": "lost update"},
    )
    assert stale.status_code == 409 and stale.json()["error"]["code"] == "stale_version"
    assert client.get(f"/api/v1/projects/{p['id']}", headers=admin.h).json()["objectives"] == "v2"


def test_delayed_and_dashboard_counts(client: TestClient, admin: Account) -> None:
    past = (date.today() - timedelta(days=3)).isoformat()
    a = make_project(admin, "LATE", target_date=past)
    client.patch(
        f"/api/v1/projects/{a['id']}", headers=admin.h, json={"row_version": 1, "status": "active"}
    )
    b = make_project(admin, "RISKY")
    client.patch(
        f"/api/v1/projects/{b['id']}", headers=admin.h, json={"row_version": 1, "health": "at_risk"}
    )
    c = make_project(admin, "DONE")
    client.patch(
        f"/api/v1/projects/{c['id']}",
        headers=admin.h,
        json={"row_version": 1, "status": "completed"},
    )
    d = client.get("/api/v1/dashboard", headers=admin.h).json()
    assert d["counts"] == {"total": 3, "active": 1, "completed": 1, "delayed": 1, "at_risk": 1}
    assert len(d["recent_activity"]) > 0
    assert any(w["widget"] == "pending_approvals" for w in d["unavailable"])


def test_date_validation(client: TestClient, admin: Account) -> None:
    r = client.post(
        "/api/v1/projects",
        headers=admin.h,
        json={
            "key": "DATE",
            "name": "Dates",
            "methodology": "spiral",
            "start_date": "2026-05-01",
            "target_date": "2026-01-01",
        },
    )
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_dates"


def test_archive_hides_project(client: TestClient, admin: Account) -> None:
    p = make_project(admin)
    assert client.delete(f"/api/v1/projects/{p['id']}", headers=admin.h).status_code == 204
    assert client.get(f"/api/v1/projects/{p['id']}", headers=admin.h).status_code == 404
    assert client.get("/api/v1/projects", headers=admin.h).json()["total"] == 0


def test_membership_permissions_and_notifications(client: TestClient, admin: Account) -> None:
    dev = invite_and_join(admin, "dev@acme.io")
    p = make_project(admin)
    # Non-member of the project cannot see it, even inside the same organization.
    assert client.get(f"/api/v1/projects/{p['id']}", headers=dev.h).status_code == 404
    add = client.post(
        f"/api/v1/projects/{p['id']}/members",
        headers=admin.h,
        json={"user_id": dev.user_id, "roles": ["developer"]},
    )
    assert add.status_code == 201
    got = client.get(f"/api/v1/projects/{p['id']}", headers=dev.h).json()
    assert got["capabilities"] == {"can_edit": False, "can_manage_members": False}
    # A developer can view but not edit or manage members.
    assert (
        client.patch(
            f"/api/v1/projects/{p['id']}", headers=dev.h, json={"row_version": 1, "name": "Hacked"}
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/projects/{p['id']}/members",
            headers=dev.h,
            json={"user_id": admin.user_id, "roles": ["viewer"]},
        ).status_code
        == 403
    )
    notes = client.get("/api/v1/notifications?unread_only=true", headers=dev.h).json()
    assert notes["total"] == 1 and "added to" in notes["items"][0]["title"]
    nid = notes["items"][0]["id"]
    assert client.post(f"/api/v1/notifications/{nid}/read", headers=dev.h).status_code == 204
    assert client.get("/api/v1/notifications?unread_only=true", headers=dev.h).json()["total"] == 0
    # Another user cannot read someone else's notification.
    assert client.post(f"/api/v1/notifications/{nid}/read", headers=admin.h).status_code == 404


def test_last_project_manager_cannot_be_removed(client: TestClient, admin: Account) -> None:
    p = make_project(admin)
    r = client.delete(f"/api/v1/projects/{p['id']}/members/{admin.user_id}", headers=admin.h)
    assert r.status_code == 400 and r.json()["error"]["code"] == "last_project_manager"
    r = client.patch(
        f"/api/v1/projects/{p['id']}/members/{admin.user_id}",
        headers=admin.h,
        json={"roles": ["viewer"]},
    )
    assert r.status_code == 400


def test_invalid_role_rejected(client: TestClient, admin: Account) -> None:
    dev = invite_and_join(admin, "r@acme.io")
    p = make_project(admin)
    r = client.post(
        f"/api/v1/projects/{p['id']}/members",
        headers=admin.h,
        json={"user_id": dev.user_id, "roles": ["god_mode"]},
    )
    assert r.status_code == 422


def test_cross_tenant_isolation(client: TestClient, admin: Account) -> None:
    mine = make_project(admin, "MINE")
    other = register(client, "boss@other.io", org="Other Org")
    theirs = make_project(other, "THEIRS")
    assert client.get(f"/api/v1/projects/{mine['id']}", headers=other.h).status_code == 404
    assert (
        client.patch(
            f"/api/v1/projects/{mine['id']}",
            headers=other.h,
            json={"row_version": 1, "name": "owned"},
        ).status_code
        == 404
    )
    assert client.get(f"/api/v1/projects/{mine['id']}/activity", headers=other.h).status_code == 404
    assert client.get(f"/api/v1/projects/{mine['id']}/members", headers=other.h).status_code == 404
    listed = client.get("/api/v1/projects", headers=other.h).json()
    assert [p["key"] for p in listed["items"]] == ["THEIRS"]
    # Cannot add a user from another organization to my project.
    r = client.post(
        f"/api/v1/projects/{mine['id']}/members",
        headers=admin.h,
        json={"user_id": other.user_id, "roles": ["viewer"]},
    )
    assert r.status_code == 400 and r.json()["error"]["code"] == "not_org_member"
    assert theirs["key"] == "THEIRS"
    assert client.get("/api/v1/org/audit-logs", headers=other.h).json()["total"] > 0
    own_actions = {
        a["action"]
        for a in client.get("/api/v1/org/audit-logs?page_size=100", headers=other.h).json()["items"]
    }
    assert "project.created" in own_actions
    assert client.get("/api/v1/dashboard", headers=other.h).json()["counts"]["total"] == 1
