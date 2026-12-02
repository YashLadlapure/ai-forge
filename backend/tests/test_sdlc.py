from fastapi.testclient import TestClient

from tests.conftest import Account, invite_and_join, make_project, register


def _u(pid: str, tail: str = "") -> str:
    return f"/api/v1/projects/{pid}{tail}"


def _join(admin: Account, pid: str, email: str, role: str) -> Account:
    acc = invite_and_join(admin, email)
    r = admin.client.post(
        _u(pid, "/members"), json={"user_id": acc.user_id, "roles": [role]}, headers=admin.h
    )
    assert r.status_code == 201, r.text
    return acc


def _artifact(acc: Account, pid: str, **body: object) -> dict[str, object]:
    payload = {
        "type": "prd",
        "title": "Product requirements",
        "content": "line one\nline two",
        **body,
    }
    r = acc.client.post(_u(pid, "/artifacts"), json=payload, headers=acc.h)
    assert r.status_code == 201, r.text
    return r.json()  # type: ignore[no-any-return]


def _stage(acc: Account, pid: str, key: str) -> dict[str, object]:
    wf = acc.client.get(_u(pid, "/workflow"), headers=acc.h).json()
    return next(s for s in wf["stages"] if s["key"] == key)


def _approve(acc: Account, pid: str, art_id: str) -> None:
    approvals = acc.client.get("/api/v1/approvals?status=pending", headers=acc.h).json()["items"]
    req = next(a for a in approvals if a["artifact_id"] == art_id)
    r = acc.client.post(
        f"/api/v1/approvals/{req['id']}/approve", json={"comments": "ok"}, headers=acc.h
    )
    assert r.status_code == 200, r.text


def test_every_methodology_gets_stages_and_columns(admin: Account) -> None:
    for i, m in enumerate(
        ["agile_scrum", "waterfall", "iterative", "incremental", "v_model", "spiral", "hybrid"]
    ):
        pid = str(make_project(admin, f"M{i}X", methodology=m)["id"])
        wf = admin.client.get(_u(pid, "/workflow"), headers=admin.h).json()
        assert wf["methodology"] == m and len(wf["stages"]) >= 4 and wf["can_manage"] is True
        assert [s["status"] for s in wf["stages"]][0] == "active"
        assert all(s["status"] == "pending" for s in wf["stages"][1:])
    vm = admin.client.get(_u(pid, "/board"), headers=admin.h)
    assert vm.status_code == 200


def test_phase_cannot_complete_until_ready_then_hands_off(admin: Account) -> None:
    pid = str(make_project(admin)["id"])
    architect = _join(admin, pid, "arch@acme.io", "architect")
    discovery = _stage(admin, pid, "discovery")
    sid = discovery["id"]
    # Not ready: needs an approved PRD.
    r = admin.client.post(
        _u(pid, f"/workflow/stages/{sid}/transition"), json={"action": "complete"}, headers=admin.h
    )
    assert r.status_code == 409 and r.json()["error"]["code"] == "not_ready"
    assert r.json()["error"]["details"][0]["label"] == "Approved prd"
    # A draft PRD is still not enough; an approved one is.
    art = _artifact(admin, pid)
    r = admin.client.post(
        _u(pid, f"/workflow/stages/{sid}/transition"), json={"action": "complete"}, headers=admin.h
    )
    assert r.status_code == 409
    assert (
        admin.client.post(_u(pid, f"/artifacts/{art['id']}/submit"), headers=admin.h).status_code
        == 200
    )
    _approve(admin, pid, str(art["id"]))  # sole project manager may approve their own submission
    assert _stage(admin, pid, "discovery")["ready"] is True
    r = admin.client.post(
        _u(pid, f"/workflow/stages/{sid}/transition"),
        json={"action": "complete", "note": "PRD signed off"},
        headers=admin.h,
    )
    assert r.status_code == 200
    stages = {s["key"]: s["status"] for s in r.json()["stages"]}
    assert stages["discovery"] == "completed" and stages["planning"] == "active"
    # Handoff: the architect owns "planning" and is told.
    notes = architect.client.get("/api/v1/notifications", headers=architect.h).json()["items"]
    assert any(n["type"] == "workflow.handoff" for n in notes)
    hist = admin.client.get(_u(pid, "/workflow/history"), headers=admin.h).json()
    assert hist[0]["note"] == "PRD signed off" and hist[0]["to_status"] == "completed"
    # Reopen puts the next phase back to pending.
    r = admin.client.post(
        _u(pid, f"/workflow/stages/{sid}/transition"), json={"action": "reopen"}, headers=admin.h
    )
    assert {s["key"]: s["status"] for s in r.json()["stages"]}["planning"] == "pending"
    # Only project managers can drive the workflow.
    dev = _join(admin, pid, "dev@acme.io", "developer")
    r = dev.client.post(
        _u(pid, f"/workflow/stages/{sid}/transition"), json={"action": "complete"}, headers=dev.h
    )
    assert r.status_code == 403


def test_versions_diff_and_stale_edit(admin: Account) -> None:
    pid = str(make_project(admin)["id"])
    art = _artifact(admin, pid)
    aid = art["id"]
    r = admin.client.post(
        _u(pid, f"/artifacts/{aid}/revisions"),
        json={
            "base_version": 1,
            "content": "line one\nline 2 changed\nline three",
            "change_note": "edit",
        },
        headers=admin.h,
    )
    assert r.status_code == 201 and r.json()["current_version"] == 2
    stale = admin.client.post(
        _u(pid, f"/artifacts/{aid}/revisions"),
        json={"base_version": 1, "content": "mine"},
        headers=admin.h,
    )
    assert stale.status_code == 409 and stale.json()["error"]["code"] == "stale_version"
    versions = admin.client.get(_u(pid, f"/artifacts/{aid}/versions"), headers=admin.h).json()
    assert [v["number"] for v in versions] == [2, 1]
    v1 = admin.client.get(_u(pid, f"/artifacts/{aid}/versions/1"), headers=admin.h).json()
    assert v1["content"] == "line one\nline two"  # old versions are immutable
    d = admin.client.get(_u(pid, f"/artifacts/{aid}/diff?from=1&to=2"), headers=admin.h).json()
    assert d["added"] == 2 and d["removed"] == 1 and "+line three" in d["diff"]
    assert (
        admin.client.get(_u(pid, f"/artifacts/{aid}/versions/9"), headers=admin.h).status_code
        == 404
    )
    detail = admin.client.get(_u(pid, f"/artifacts/{aid}"), headers=admin.h).json()
    assert detail["content"].startswith("line one") and detail["current_version"] == 2


def test_approval_flow_rules(admin: Account) -> None:
    pid = str(make_project(admin)["id"])
    second_pm = _join(admin, pid, "pm2@acme.io", "project_manager")
    dev = _join(admin, pid, "dev@acme.io", "developer")
    art = _artifact(dev, pid, title="Dev notes")
    aid = str(art["id"])
    assert (
        dev.client.post(_u(pid, f"/artifacts/{aid}/submit"), headers=dev.h).json()["status"]
        == "in_review"
    )
    # In review: editing is locked and double submit is refused.
    r = dev.client.post(
        _u(pid, f"/artifacts/{aid}/revisions"),
        json={"base_version": 1, "content": "x"},
        headers=dev.h,
    )
    assert r.status_code == 409 and r.json()["error"]["code"] == "in_review"
    assert dev.client.post(_u(pid, f"/artifacts/{aid}/submit"), headers=dev.h).status_code == 409
    req = admin.client.get("/api/v1/approvals?status=pending", headers=admin.h).json()["items"][0]
    # Developers cannot decide; rejection needs a reason.
    assert (
        dev.client.post(
            f"/api/v1/approvals/{req['id']}/approve", json={}, headers=dev.h
        ).status_code
        == 403
    )
    r = admin.client.post(
        f"/api/v1/approvals/{req['id']}/reject", json={"comments": ""}, headers=admin.h
    )
    assert r.status_code == 422 and r.json()["error"]["code"] == "comments_required"
    r = admin.client.post(
        f"/api/v1/approvals/{req['id']}/request-revision",
        json={"comments": "Add scope"},
        headers=admin.h,
    )
    assert r.json()["status"] == "revision_requested"
    notes = dev.client.get("/api/v1/notifications", headers=dev.h).json()["items"]
    assert any(n["type"] == "approval.revision_requested" for n in notes)
    assert (
        admin.client.post(
            f"/api/v1/approvals/{req['id']}/approve", json={}, headers=admin.h
        ).status_code
        == 409
    )
    # Back to draft: revise, resubmit; a second PM must decide on a PM's own submission.
    assert dev.client.get(_u(pid, f"/artifacts/{aid}"), headers=dev.h).json()["status"] == "draft"
    mine = _artifact(admin, pid, title="PM doc")
    admin.client.post(_u(pid, f"/artifacts/{mine['id']}/submit"), headers=admin.h)
    own = next(
        a
        for a in admin.client.get("/api/v1/approvals?status=pending", headers=admin.h).json()[
            "items"
        ]
        if a["artifact_id"] == mine["id"]
    )
    r = admin.client.post(f"/api/v1/approvals/{own['id']}/approve", json={}, headers=admin.h)
    assert r.status_code == 403
    r = second_pm.client.post(
        f"/api/v1/approvals/{own['id']}/approve", json={"comments": "fine"}, headers=second_pm.h
    )
    assert r.status_code == 200 and r.json()["decided_by_name"] == "pm2"
    after = admin.client.get(_u(pid, f"/artifacts/{mine['id']}"), headers=admin.h).json()
    assert after["status"] == "approved" and after["approved_version"] == 1
    # Editing an approved artifact makes a new draft version but keeps the approved version number.
    r = admin.client.post(
        _u(pid, f"/artifacts/{mine['id']}/revisions"),
        json={"base_version": 1, "content": "v2"},
        headers=admin.h,
    )
    assert r.json()["status"] == "draft" and r.json()["approved_version"] == 1


def test_artifact_permissions_hide_and_restrict(admin: Account) -> None:
    pid = str(make_project(admin)["id"])
    dev = _join(admin, pid, "dev@acme.io", "developer")
    qa = _join(admin, pid, "qa@acme.io", "qa_engineer")
    sec = _artifact(admin, pid, type="risk_register", title="Security findings")
    aid = sec["id"]
    # Deny developers; only QA and security may edit.
    rules = [
        {"subject_type": "role", "subject": "developer", "action": "view", "effect": "deny"},
        {"subject_type": "role", "subject": "qa_engineer", "action": "edit", "effect": "allow"},
    ]
    r = admin.client.put(_u(pid, f"/artifacts/{aid}/permissions"), json=rules, headers=admin.h)
    assert r.status_code == 200
    assert dev.client.get(_u(pid, f"/artifacts/{aid}"), headers=dev.h).status_code == 404
    assert dev.client.get(_u(pid, "/artifacts"), headers=dev.h).json()["total"] == 0
    assert qa.client.get(_u(pid, f"/artifacts/{aid}"), headers=qa.h).json()["can_edit"] is True
    other = _artifact(admin, pid, title="Public notes", type="other")
    assert dev.client.get(_u(pid, "/artifacts"), headers=dev.h).json()["total"] == 1
    # Hidden artifacts do not leak through relationships.
    admin.client.post(
        _u(pid, f"/artifacts/{other['id']}/relationships"),
        json={"to_id": aid, "kind": "relates"},
        headers=admin.h,
    )
    assert (
        dev.client.get(_u(pid, f"/artifacts/{other['id']}/relationships"), headers=dev.h).json()
        == []
    )
    assert (
        len(
            admin.client.get(
                _u(pid, f"/artifacts/{other['id']}/relationships"), headers=admin.h
            ).json()
        )
        == 1
    )
    # The edit allow-list excludes the developer even for visible artifacts, and PMs are never locked out.
    admin.client.put(
        _u(pid, f"/artifacts/{other['id']}/permissions"),
        json=[
            {"subject_type": "role", "subject": "qa_engineer", "action": "edit", "effect": "allow"}
        ],
        headers=admin.h,
    )
    r = dev.client.post(
        _u(pid, f"/artifacts/{other['id']}/revisions"),
        json={"base_version": 1, "content": "x"},
        headers=dev.h,
    )
    assert r.status_code == 403
    r = admin.client.post(
        _u(pid, f"/artifacts/{other['id']}/revisions"),
        json={"base_version": 1, "content": "x"},
        headers=admin.h,
    )
    assert r.status_code == 201
    # Only PMs/owners can change permissions; unknown roles are rejected; changes are audited.
    assert (
        qa.client.put(_u(pid, f"/artifacts/{aid}/permissions"), json=[], headers=qa.h).status_code
        == 403
    )
    bad = admin.client.put(
        _u(pid, f"/artifacts/{aid}/permissions"),
        json=[{"subject_type": "role", "subject": "wizard", "action": "view", "effect": "deny"}],
        headers=admin.h,
    )
    assert bad.status_code == 422
    audit = admin.client.get(
        "/api/v1/org/audit-logs?action=artifact.permissions_changed", headers=admin.h
    ).json()
    assert audit["total"] == 2


def test_artifacts_and_approvals_are_tenant_isolated(admin: Account, client: TestClient) -> None:
    pid = str(make_project(admin)["id"])
    art = _artifact(admin, pid)
    admin.client.post(_u(pid, f"/artifacts/{art['id']}/submit"), headers=admin.h)
    outsider = register(client, "x@other.io", org="Other")
    assert (
        outsider.client.get(_u(pid, f"/artifacts/{art['id']}"), headers=outsider.h).status_code
        == 404
    )
    assert outsider.client.get(_u(pid, "/artifacts"), headers=outsider.h).status_code == 404
    assert outsider.client.get("/api/v1/approvals", headers=outsider.h).json()["total"] == 0
    req = admin.client.get("/api/v1/approvals", headers=admin.h).json()["items"][0]
    assert (
        outsider.client.get(f"/api/v1/approvals/{req['id']}", headers=outsider.h).status_code == 404
    )
    r = outsider.client.post(f"/api/v1/approvals/{req['id']}/approve", json={}, headers=outsider.h)
    assert r.status_code == 404
    colleague = invite_and_join(admin, "nomember@acme.io")
    assert (
        colleague.client.get(_u(pid, f"/artifacts/{art['id']}"), headers=colleague.h).status_code
        == 404
    )
    assert colleague.client.get("/api/v1/approvals", headers=colleague.h).json()["total"] == 0


def test_comments_on_artifacts_notify_owner(admin: Account) -> None:
    pid = str(make_project(admin)["id"])
    dev = _join(admin, pid, "dev@acme.io", "developer")
    art = _artifact(dev, pid, title="Dev doc", type="other")
    r = admin.client.post(
        _u(pid, f"/artifacts/{art['id']}/comments"),
        json={"body": "Please add detail"},
        headers=admin.h,
    )
    assert r.status_code == 201
    listed = dev.client.get(_u(pid, f"/artifacts/{art['id']}/comments"), headers=dev.h).json()
    assert listed[0]["body"] == "Please add detail"
    notes = dev.client.get("/api/v1/notifications", headers=dev.h).json()["items"]
    assert any(n["type"] == "comment.added" for n in notes)
