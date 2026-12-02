from datetime import UTC, datetime, timedelta
from typing import Any

from tests.conftest import Account, make_project, register
from tests.test_ai import _join as join_role
from tests.test_ai import _register_model, _run


def _u(pid: str, tail: str = "") -> str:
    return f"/api/v1/projects/{pid}{tail}"


def _deploy(acc: Account, pid: str, env: str, status: str, hours_ago: float, v: str) -> Any:
    when = (datetime.now(UTC) - timedelta(hours=hours_ago)).isoformat()
    return acc.client.post(
        _u(pid, "/deployments"),
        json={"environment": env, "version": v, "status": status, "deployed_at": when},
        headers=acc.h,
    )


def test_deployments_are_recorded_by_deploy_roles_and_summarised(admin: Account) -> None:
    pid = str(make_project(admin)["id"])
    dev = join_role(admin, pid, "developer")
    assert _deploy(dev, pid, "production", "succeeded", 1, "v1").status_code == 403
    ops = join_role(admin, pid, "devops_engineer")
    assert _deploy(ops, pid, "production", "succeeded", 48, "v1").status_code == 201
    assert _deploy(ops, pid, "production", "failed", 24, "v2").status_code == 201
    assert _deploy(ops, pid, "production", "succeeded", 22, "v2.1").status_code == 201
    assert _deploy(ops, pid, "staging", "succeeded", 5, "v3").status_code == 201
    future = (datetime.now(UTC) + timedelta(days=2)).isoformat()
    r = ops.client.post(
        _u(pid, "/deployments"),
        json={
            "environment": "staging",
            "version": "v9",
            "status": "succeeded",
            "deployed_at": future,
        },
        headers=ops.h,
    )
    assert r.status_code == 400

    s = dev.client.get(_u(pid, "/deployments/summary"), headers=dev.h).json()  # any member reads
    assert (s["total"], s["failed"], s["change_failure_rate"]) == (4, 1, 0.25)
    assert s["mean_time_to_restore_hours"] == 2.0 and s["restores_measured"] == 1
    prod = next(e for e in s["environments"] if e["environment"] == "production")
    assert prod["last_version"] == "v2.1" and prod["healthy"] is True
    dev_env = next(e for e in s["environments"] if e["environment"] == "development")
    assert dev_env["healthy"] is None
    only_prod = admin.client.get(
        _u(pid, "/deployments/summary?environment=production"), headers=admin.h
    ).json()
    assert only_prod["total"] == 3

    page = admin.client.get(_u(pid, "/deployments?page_size=2"), headers=admin.h).json()
    assert page["total"] == 4 and len(page["items"]) == 2
    assert page["items"][0]["version"] == "v3"  # newest first

    outsider = register(admin.client, "someone@other.io", org="Other")
    assert outsider.client.get(_u(pid, "/deployments"), headers=outsider.h).status_code == 404


def test_a_failed_latest_deployment_marks_the_environment_unhealthy(admin: Account) -> None:
    pid = str(make_project(admin)["id"])
    _deploy(admin, pid, "production", "succeeded", 10, "v1")
    _deploy(admin, pid, "production", "rolled_back", 1, "v2")
    s = admin.client.get(_u(pid, "/deployments/summary"), headers=admin.h).json()
    prod = next(e for e in s["environments"] if e["environment"] == "production")
    assert prod["healthy"] is False and prod["last_good_version"] == "v1"
    assert s["mean_time_to_restore_hours"] is None  # nothing restored yet


def test_project_analytics_counts_flow_tests_and_hides_security_from_others(
    admin: Account,
) -> None:
    pid = str(make_project(admin)["id"])
    story = admin.client.post(
        _u(pid, "/work-items"), json={"type": "story", "title": "Pay"}, headers=admin.h
    ).json()
    admin.client.post(
        _u(pid, "/work-items"), json={"type": "bug", "title": "Crash"}, headers=admin.h
    )
    case = admin.client.post(
        _u(pid, "/test-cases"), json={"title": "Pay works"}, headers=admin.h
    ).json()
    for result in ("pass", "pass", "fail"):
        admin.client.post(
            _u(pid, f"/test-cases/{case['id']}/executions"),
            json={"result": result},
            headers=admin.h,
        )
    a = admin.client.get(_u(pid, "/analytics"), headers=admin.h).json()
    assert a["totals"]["work_items"] == 2 and a["totals"]["open_bugs"] == 1
    assert a["pass_rate"] == 0.667 and len(a["weeks"]) == 8
    assert a["weeks"][-1]["created"] == 2 and a["weeks"][-1]["passed"] == 2
    assert a["security"] == []  # allowed, nothing open
    assert {m["kind"] for m in a["ml"]} == {"effort", "defect", "late"}
    assert all(not m["available"] and not m["reliable"] for m in a["ml"])
    assert story["id"]
    viewer = join_role(admin, pid, "viewer")
    assert viewer.client.get(_u(pid, "/analytics"), headers=viewer.h).json()["security"] is None


def test_agent_usage_and_model_comparison(admin: Account) -> None:
    _register_model(admin)
    pid = str(make_project(admin)["id"])
    run = _run(admin, pid, "requirements").json()
    assert run["id"]
    a = admin.client.get(_u(pid, "/analytics"), headers=admin.h).json()
    usage = next(x for x in a["agents"] if x["agent_key"] == "requirements")
    assert usage["runs"] == 1 and usage["succeeded"] == 1 and usage["approval_rate"] is None

    cmp_ = admin.client.get("/api/v1/org/analytics/models", headers=admin.h)
    assert cmp_.status_code == 200
    m = cmp_.json()["models"][0]
    assert m["calls"] >= 1 and m["error_rate"] == 0.0 and m["approval_rate"] is None
    assert cmp_.json()["note"]
    member = join_role(admin, pid, "developer")
    assert member.client.get("/api/v1/org/analytics/models", headers=member.h).status_code == 403


def test_org_analytics_only_covers_projects_the_user_belongs_to(admin: Account) -> None:
    mine = str(make_project(admin, key="AAA")["id"])
    _deploy(admin, mine, "production", "failed", 2, "v1")
    full = admin.client.get("/api/v1/org/analytics", headers=admin.h).json()
    assert full["deployments"]["total"] == 1 and full["projects_by_status"]
    outsider = register(admin.client, "lone@other.io", org="Other")
    empty = outsider.client.get("/api/v1/org/analytics", headers=outsider.h).json()
    assert empty["deployments"]["total"] == 0 and empty["projects_by_status"] == {}
    assert admin.client.get("/api/v1/org/analytics?days=3", headers=admin.h).status_code == 422
