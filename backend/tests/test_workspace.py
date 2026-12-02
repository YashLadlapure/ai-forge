import uuid

from fastapi.testclient import TestClient

from tests.conftest import Account, invite_and_join, make_project, register


def _add_member(admin: Account, project_id: str, user: Account, role: str) -> None:
    r = admin.client.post(
        f"/api/v1/projects/{project_id}/members",
        json={"user_id": user.user_id, "roles": [role]},
        headers=admin.h,
    )
    assert r.status_code == 201, r.text


def _item(acc: Account, pid: str, **body: object) -> dict[str, object]:
    payload = {"type": "task", "title": "A task", **body}
    r = acc.client.post(f"/api/v1/projects/{pid}/work-items", json=payload, headers=acc.h)
    assert r.status_code == 201, r.text
    return r.json()  # type: ignore[no-any-return]


def _url(pid: str, tail: str = "") -> str:
    return f"/api/v1/projects/{pid}{tail}"


def test_keys_hierarchy_and_requirement_rules(admin: Account) -> None:
    pid = str(make_project(admin)["id"])
    epic = _item(admin, pid, type="epic", title="Checkout")
    story = _item(admin, pid, type="story", title="Pay by card", parent_id=epic["id"])
    task = _item(admin, pid, type="task", title="Card form", parent_id=story["id"])
    assert (epic["key"], story["key"], task["key"]) == ("BOOK-1", "BOOK-2", "BOOK-3")
    assert story["parent_key"] == "BOOK-1"
    # A task cannot hang under another task; an epic cannot have a parent.
    r = admin.client.post(
        _url(pid, "/work-items"),
        json={"type": "task", "title": "Nested", "parent_id": task["id"]},
        headers=admin.h,
    )
    assert r.status_code == 400 and r.json()["error"]["code"] == "invalid_parent"
    r = admin.client.post(
        _url(pid, "/work-items"),
        json={"type": "epic", "title": "Child epic", "parent_id": epic["id"]},
        headers=admin.h,
    )
    assert r.status_code == 400
    # Requirements need a kind and use their own statuses.
    r = admin.client.post(
        _url(pid, "/work-items"),
        json={"type": "requirement", "title": "Must log in"},
        headers=admin.h,
    )
    assert r.status_code == 422 and r.json()["error"]["code"] == "requirement_kind_required"
    req = _item(admin, pid, type="requirement", title="Must log in", requirement_kind="functional")
    assert req["status"] == "proposed"
    r = admin.client.patch(
        _url(pid, f"/work-items/{req['id']}"),
        json={"row_version": req["row_version"], "status": "in_progress"},
        headers=admin.h,
    )
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_status"


def test_optimistic_concurrency_and_clear(admin: Account) -> None:
    pid = str(make_project(admin)["id"])
    item = _item(admin, pid, story_points=3)
    url = _url(pid, f"/work-items/{item['id']}")
    ok = admin.client.patch(url, json={"row_version": 1, "title": "Renamed"}, headers=admin.h)
    assert ok.status_code == 200 and ok.json()["row_version"] == 2
    stale = admin.client.patch(url, json={"row_version": 1, "title": "Other"}, headers=admin.h)
    assert stale.status_code == 409 and stale.json()["error"]["code"] == "stale_version"
    cleared = admin.client.patch(
        url, json={"row_version": 2, "clear": ["story_points"]}, headers=admin.h
    )
    assert cleared.json()["story_points"] is None and cleared.json()["title"] == "Renamed"


def test_roles_and_tenant_isolation(admin: Account, client: TestClient) -> None:
    pid = str(make_project(admin)["id"])
    viewer = invite_and_join(admin, "viewer@acme.io")
    dev = invite_and_join(admin, "dev@acme.io")
    _add_member(admin, pid, viewer, "viewer")
    _add_member(admin, pid, dev, "developer")
    item = _item(admin, pid)
    # Viewers read but cannot write; developers can edit work.
    assert viewer.client.get(_url(pid, "/work-items"), headers=viewer.h).status_code == 200
    r = viewer.client.post(
        _url(pid, "/work-items"), json={"type": "task", "title": "No"}, headers=viewer.h
    )
    assert r.status_code == 403
    r = dev.client.patch(
        _url(pid, f"/work-items/{item['id']}"),
        json={"row_version": 1, "priority": "high"},
        headers=dev.h,
    )
    assert r.status_code == 200
    # Viewers may still comment.
    r = viewer.client.post(
        _url(pid, f"/work-items/{item['id']}/comments"),
        json={"body": "Looks good"},
        headers=viewer.h,
    )
    assert r.status_code == 201
    # Another organization and non-members see nothing (404, not 403).
    outsider = register(client, "x@other.io", org="Other")
    assert outsider.client.get(_url(pid, "/work-items"), headers=outsider.h).status_code == 404
    assert (
        outsider.client.get(_url(pid, f"/work-items/{item['id']}"), headers=outsider.h).status_code
        == 404
    )
    colleague = invite_and_join(admin, "nomember@acme.io")
    assert colleague.client.get(_url(pid, "/board"), headers=colleague.h).status_code == 404
    # Developers cannot manage sprints.
    r = dev.client.post(_url(pid, "/sprints"), json={"name": "Sprint 1"}, headers=dev.h)
    assert r.status_code == 403


def test_assignee_must_be_member_and_is_notified(admin: Account) -> None:
    pid = str(make_project(admin)["id"])
    dev = invite_and_join(admin, "dev2@acme.io")
    r = admin.client.post(
        _url(pid, "/work-items"),
        json={"type": "task", "title": "xx", "assignee_id": dev.user_id},
        headers=admin.h,
    )
    assert r.status_code == 400 and r.json()["error"]["code"] == "not_project_member"
    _add_member(admin, pid, dev, "developer")
    _item(admin, pid, assignee_id=dev.user_id, title="Fix login")
    notes = dev.client.get("/api/v1/notifications", headers=dev.h).json()["items"]
    assert any(n["type"] == "work.assigned" and "BOOK-1" in n["title"] for n in notes)


def test_ranking_move_and_filters(admin: Account) -> None:
    pid = str(make_project(admin)["id"])
    a, b, c = (_item(admin, pid, title=t) for t in ("first", "second", "third"))
    r = admin.client.post(
        _url(pid, f"/work-items/{c['id']}/move"), json={"before_id": a["id"]}, headers=admin.h
    )
    assert r.status_code == 200
    titles = [
        i["title"]
        for i in admin.client.get(_url(pid, "/work-items"), headers=admin.h).json()["items"]
    ]
    assert titles == ["third", "first", "second"]
    r = admin.client.post(
        _url(pid, f"/work-items/{b['id']}/move"), json={"status": "in_progress"}, headers=admin.h
    )
    assert r.json()["status"] == "in_progress"
    by_status = admin.client.get(
        _url(pid, "/work-items?status=in_progress"), headers=admin.h
    ).json()
    assert [i["title"] for i in by_status["items"]] == ["second"]
    by_key = admin.client.get(_url(pid, "/work-items?q=BOOK-2"), headers=admin.h).json()
    assert by_key["total"] == 1
    bad = admin.client.post(
        _url(pid, f"/work-items/{a['id']}/move"), json={"status": "nope"}, headers=admin.h
    )
    assert bad.status_code == 422


def test_dependencies_block_and_reject_cycles(admin: Account) -> None:
    pid = str(make_project(admin)["id"])
    a, b, c = (_item(admin, pid, title=t) for t in ("Alpha", "Bravo", "Charlie"))
    link = lambda src, dst, kind="blocks": admin.client.post(  # noqa: E731
        _url(pid, f"/work-items/{src['id']}/links"),
        json={"to_id": dst["id"], "kind": kind},
        headers=admin.h,
    )
    assert link(a, b).status_code == 201
    assert link(b, c).status_code == 201
    assert link(a, b).status_code == 409  # duplicate
    cyc = link(c, a)
    assert cyc.status_code == 409 and cyc.json()["error"]["code"] == "dependency_cycle"
    assert link(a, a).status_code == 400
    items = {
        i["title"]: i
        for i in admin.client.get(_url(pid, "/work-items"), headers=admin.h).json()["items"]
    }
    assert items["Bravo"]["blocked_by_open"] == 1 and items["Alpha"]["blocked_by_open"] == 0
    # Finishing the blocker unblocks B.
    admin.client.post(
        _url(pid, f"/work-items/{a['id']}/move"), json={"status": "done"}, headers=admin.h
    )
    b_now = admin.client.get(_url(pid, f"/work-items/{b['id']}"), headers=admin.h).json()
    assert b_now["blocked_by_open"] == 0
    links = admin.client.get(_url(pid, f"/work-items/{b['id']}/links"), headers=admin.h).json()
    assert {(x["direction"], x["other_key"]) for x in links} == {
        ("incoming", "BOOK-1"),
        ("outgoing", "BOOK-3"),
    }


def test_sprint_lifecycle_and_board(admin: Account) -> None:
    pid = str(make_project(admin)["id"])
    t1, t2 = (
        _item(admin, pid, title="one", story_points=3),
        _item(admin, pid, title="two", story_points=5),
    )
    sprint = admin.client.post(
        _url(pid, "/sprints"), json={"name": "Sprint 1"}, headers=admin.h
    ).json()
    sid = sprint["id"]
    empty = admin.client.post(_url(pid, f"/sprints/{sid}/start"), headers=admin.h)
    assert empty.status_code == 400 and empty.json()["error"]["code"] == "empty_sprint"
    r = admin.client.post(
        _url(pid, f"/sprints/{sid}/items"), json={"item_ids": [t1["id"], t2["id"]]}, headers=admin.h
    )
    assert r.json()["points_total"] == 8
    backlog = admin.client.get(_url(pid, "/work-items?backlog=true"), headers=admin.h).json()
    assert backlog["total"] == 0
    assert (
        admin.client.post(_url(pid, f"/sprints/{sid}/start"), headers=admin.h).json()["status"]
        == "active"
    )
    second = admin.client.post(
        _url(pid, "/sprints"), json={"name": "Sprint 2"}, headers=admin.h
    ).json()
    again = admin.client.post(_url(pid, f"/sprints/{second['id']}/start"), headers=admin.h)
    assert again.status_code == 409
    board = admin.client.get(_url(pid, "/board"), headers=admin.h).json()
    assert board["sprint_name"] == "Sprint 1"
    assert [c["key"] for c in board["columns"]] == ["todo", "in_progress", "in_review", "done"]
    assert sum(len(c["items"]) for c in board["columns"]) == 2
    admin.client.post(
        _url(pid, f"/work-items/{t1['id']}/move"), json={"status": "done"}, headers=admin.h
    )
    done = admin.client.post(_url(pid, f"/sprints/{sid}/complete"), json={}, headers=admin.h).json()
    assert done["status"] == "completed" and done["points_done"] == 3
    # The unfinished item returned to the backlog; completed sprints are closed to new items.
    assert (
        admin.client.get(_url(pid, "/work-items?backlog=true"), headers=admin.h).json()["total"]
        == 1
    )
    r = admin.client.post(
        _url(pid, f"/sprints/{sid}/items"), json={"item_ids": [t2["id"]]}, headers=admin.h
    )
    assert r.status_code == 409


def test_waterfall_has_no_sprints_but_its_own_board(admin: Account) -> None:
    pid = str(make_project(admin, "WFALL", methodology="waterfall")["id"])
    r = admin.client.post(_url(pid, "/sprints"), json={"name": "Sprint A"}, headers=admin.h)
    assert r.status_code == 400 and r.json()["error"]["code"] == "sprints_unsupported"
    board = admin.client.get(_url(pid, "/board"), headers=admin.h).json()
    assert board["uses_sprints"] is False
    assert [c["key"] for c in board["columns"]] == ["todo", "in_progress", "blocked", "done"]


def test_milestones_and_overview(admin: Account) -> None:
    pid = str(make_project(admin)["id"])
    m = admin.client.post(
        _url(pid, "/milestones"), json={"name": "Beta", "due_date": "2020-01-01"}, headers=admin.h
    ).json()
    assert m["is_overdue"] is True
    item = _item(admin, pid, milestone_id=m["id"], due_date="2020-01-01")
    _item(admin, pid, title="unassigned")
    ov = admin.client.get(_url(pid, "/overview"), headers=admin.h).json()
    assert ov["open_items"] == 2 and ov["unassigned_open"] == 2 and ov["overdue_items"] == 1
    assert ov["current_stage"] == "Discovery" and ov["milestones"][0]["name"] == "Beta"
    admin.client.patch(
        _url(pid, f"/milestones/{m['id']}"), json={"status": "reached"}, headers=admin.h
    )
    ms = admin.client.get(_url(pid, "/milestones"), headers=admin.h).json()
    assert ms[0]["status"] == "reached" and ms[0]["item_count"] == 1
    assert (
        admin.client.delete(_url(pid, f"/milestones/{m['id']}"), headers=admin.h).status_code == 204
    )
    assert (
        admin.client.get(_url(pid, f"/work-items/{item['id']}"), headers=admin.h).json()[
            "milestone_id"
        ]
        is None
    )
    unknown = admin.client.get(_url(str(uuid.uuid4()), "/overview"), headers=admin.h)
    assert unknown.status_code == 404
