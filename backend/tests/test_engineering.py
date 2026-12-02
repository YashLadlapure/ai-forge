import uuid
from collections.abc import Callable
from typing import Any

from app.ml import analogy
from app.orchestration.router import ModelRouter
from tests.conftest import Account, make_project, register
from tests.test_ai import (
    Scripted,
    _register_model,
    _run,
    use_providers,  # noqa: F401
)
from tests.test_ai import _join as join_role


def _u(pid: str, tail: str = "") -> str:
    return f"/api/v1/projects/{pid}{tail}"


def _item(acc: Account, pid: str, **body: object) -> dict[str, Any]:
    r = acc.client.post(
        _u(pid, "/work-items"), json={"type": "task", "title": "A task", **body}, headers=acc.h
    )
    assert r.status_code == 201, r.text
    return r.json()  # type: ignore[no-any-return]


def _move(acc: Account, pid: str, item_id: str, status: str) -> None:
    r = acc.client.post(
        _u(pid, f"/work-items/{item_id}/move"), json={"status": status}, headers=acc.h
    )
    assert r.status_code == 200, r.text


def _metrics(acc: Account, pid: str) -> dict[str, Any]:
    r = acc.client.get(_u(pid, "/engineering/metrics"), headers=acc.h)
    assert r.status_code == 200, r.text
    return r.json()  # type: ignore[no-any-return]


# ---- analogy engine ------------------------------------------------------------------------------
def test_analogy_predicts_from_similar_items_and_checks_itself() -> None:
    texts = [("billing invoice payment", 8.0), ("login password reset", 2.0)] * 12
    ex = [
        analogy.Example(str(i), analogy.vectorize(f"{t} variant{i}"), y)
        for i, (t, y) in enumerate(texts)
    ]
    value, near = analogy.predict("regression", analogy.vectorize("fix invoice payment bug"), ex)
    assert value == 8.0 and near and all(n.similarity > 0 for n in near)
    ev = analogy.evaluate("regression", ex)
    assert ev.reliable and ev.model_error is not None and ev.baseline_error is not None
    assert ev.model_error < ev.baseline_error
    assert not analogy.evaluate("regression", ex[:5]).reliable


def test_analogy_is_not_reliable_when_text_says_nothing() -> None:
    ex = [
        analogy.Example(str(i), analogy.vectorize(f"item{i}"), float(1 + i % 7)) for i in range(30)
    ]
    ev = analogy.evaluate("regression", ex)
    assert not ev.reliable  # nothing is similar, so it cannot beat the baseline


# ---- agents --------------------------------------------------------------------------------------
def test_monitoring_agent_receives_computed_metrics_and_roles_are_enforced(  # noqa: F811
    admin: Account,
    use_providers: Callable[..., ModelRouter],  # noqa: F811
) -> None:
    scripted = Scripted("demo", [])
    use_providers(demo=scripted)
    _register_model(admin)
    pid = str(make_project(admin)["id"])
    _item(admin, pid, title="Open thing")
    run = _run(admin, pid, "monitoring", task="How healthy is delivery?")
    assert run.status_code == 202, run.text
    prompt = scripted.calls[-1].user
    assert "Metrics computed by the platform" in prompt and '"open_items": 1' in prompt
    dev = join_role(admin, pid, "developer")
    assert _run(dev, pid, "monitoring").status_code == 403  # not in the monitoring agent's roles
    assert _run(dev, pid, "coding").status_code == 202


# ---- metrics -------------------------------------------------------------------------------------
def test_completion_time_is_recorded_and_cleared_on_reopen(admin: Account) -> None:
    pid = str(make_project(admin)["id"])
    a = _item(admin, pid, title="Alpha", story_points=3)
    _item(admin, pid, title="Bravo")
    m = _metrics(admin, pid)
    assert (m["open_items"], m["done_items"], m["cycle_time"]["completed_items"]) == (2, 0, 0)
    _move(admin, pid, a["id"], "done")
    m = _metrics(admin, pid)
    assert (m["open_items"], m["done_items"], m["cycle_time"]["completed_items"]) == (1, 1, 1)
    assert m["cycle_time"]["median_days"] is not None
    _move(admin, pid, a["id"], "todo")
    assert _metrics(admin, pid)["cycle_time"]["completed_items"] == 0


def test_at_risk_needs_two_signals_and_metrics_need_membership(admin: Account) -> None:
    pid = str(make_project(admin)["id"])
    _item(admin, pid, title="Late and loose", type="story", due_date="2020-01-01")
    m = _metrics(admin, pid)
    (risk,) = m["at_risk"]
    assert {"overdue", "unassigned", "no estimate"} <= set(risk["signals"])
    outsider = _register_other(admin)
    assert (
        outsider.client.get(_u(pid, "/engineering/metrics"), headers=outsider.h).status_code == 404
    )


def _register_other(admin: Account) -> Account:
    return register(admin.client, f"out-{uuid.uuid4().hex[:6]}@other.io", org="Other")


# ---- change impact -------------------------------------------------------------------------------
def test_work_item_impact_follows_blocks_children_and_flags_finished_work(admin: Account) -> None:
    pid = str(make_project(admin)["id"])
    a = _item(admin, pid, title="Alpha")
    b = _item(admin, pid, title="Bravo")
    c = _item(admin, pid, title="Charlie")
    for src, dst in ((a, b), (b, c)):
        r = admin.client.post(
            _u(pid, f"/work-items/{src['id']}/links"),
            json={"to_id": dst["id"], "kind": "blocks"},
            headers=admin.h,
        )
        assert r.status_code == 201, r.text
    _move(admin, pid, c["id"], "done")
    r = admin.client.get(
        _u(pid, "/engineering/impact"),
        params={"entity": "work_item", "id": a["id"]},
        headers=admin.h,
    )
    nodes = r.json()["nodes"]
    assert [(n["title"], n["depth"], n["needs_review"]) for n in nodes] == [
        ("Bravo", 1, False),
        ("Charlie", 2, True),
    ]


def test_artifact_impact_follows_dependents_and_never_reveals_hidden_ones(admin: Account) -> None:
    pid = str(make_project(admin)["id"])
    dev = join_role(admin, pid, "developer")

    def art(title: str) -> dict[str, Any]:
        r = admin.client.post(
            _u(pid, "/artifacts"),
            json={"type": "srs", "title": title, "content": "x"},
            headers=admin.h,
        )
        assert r.status_code == 201, r.text
        return r.json()  # type: ignore[no-any-return]

    root, shown, hidden = art("Root SRS"), art("Design"), art("Secret plan")
    for child in (shown, hidden):
        admin.client.post(
            _u(pid, f"/artifacts/{child['id']}/relationships"),
            json={"to_id": root["id"], "kind": "derived_from"},
            headers=admin.h,
        )
    admin.client.put(
        _u(pid, f"/artifacts/{hidden['id']}/permissions"),
        json=[{"subject_type": "role", "subject": "developer", "action": "view", "effect": "deny"}],
        headers=admin.h,
    )
    q = {"entity": "artifact", "id": root["id"]}
    pm_view = admin.client.get(_u(pid, "/engineering/impact"), params=q, headers=admin.h).json()
    assert {n["title"] for n in pm_view["nodes"]} == {"Design", "Secret plan"}
    dev_view = dev.client.get(_u(pid, "/engineering/impact"), params=q, headers=dev.h).json()
    assert {n["title"] for n in dev_view["nodes"]} == {"Design"}
    q2 = {"entity": "artifact", "id": hidden["id"]}
    assert (
        dev.client.get(_u(pid, "/engineering/impact"), params=q2, headers=dev.h).status_code == 404
    )


# ---- predictions ---------------------------------------------------------------------------------
def test_predictions_report_insufficient_history_then_learn_from_finished_items(
    admin: Account,
) -> None:
    pid = str(make_project(admin)["id"])
    target = _item(admin, pid, type="story", title="Fix invoice payment rounding")
    r = admin.client.get(_u(pid, f"/work-items/{target['id']}/predictions"), headers=admin.h)
    assert r.status_code == 200
    assert [p["available"] for p in r.json()["predictions"]] == [False, False, False]

    for i in range(24):
        billing = i % 2 == 0
        it = _item(
            admin,
            pid,
            type="story",
            title=f"{'Invoice payment' if billing else 'Login password'} case {i}",
            story_points=8 if billing else 2,
        )
        _move(admin, pid, it["id"], "done")
    p = admin.client.get(_u(pid, f"/work-items/{target['id']}/predictions"), headers=admin.h).json()
    effort = p["predictions"][0]
    assert effort["available"] and effort["reliable"]
    assert effort["display"] == "8 story points" and effort["neighbours"]
    late = p["predictions"][2]
    assert not late["available"]  # no finished item had a due date
