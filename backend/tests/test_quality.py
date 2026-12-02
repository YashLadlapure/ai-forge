from typing import Any

import httpx
import pytest

from app.scanning import deps as dep_scan
from app.scanning import secrets as secret_scan
from app.services import scanning
from tests.conftest import Account, make_project
from tests.test_ai import _join as join_role
from tests.test_ai import _register_model, _run


def _u(pid: str, tail: str = "") -> str:
    return f"/api/v1/projects/{pid}{tail}"


# Test credentials are assembled at run time so this file never contains a scannable secret.
AWS = "AKIA" + "ABCDEFGHIJKLMNOP"
GH = "ghp_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8"
ASSIGNED = "xK9m" + "Q2vL8pR4tW7yZ1nB5cD3"
KEY_HEADER = "-----BEGIN " + "RSA PRIVATE KEY-----"


def test_secret_rules_find_real_shapes_and_ignore_placeholders() -> None:
    text = (
        f"aws = {AWS}\n"
        f"token: {GH}\n"
        f"{KEY_HEADER}\n"
        "password = change-me-please-now\n"  # a placeholder
        f'API_KEY = "{ASSIGNED}"\n'
        "token = result.tokens_out if result else None\n"  # code, not a credential
        "plain prose with no secret\n"
    )
    hits = secret_scan.scan_text(text)
    assert {h.rule for h in hits} == {
        "aws-access-key",
        "github-token",
        "private-key",
        "assigned-secret",
    }
    assert all(AWS not in h.preview and GH not in h.preview for h in hits)
    assert all(h.line in (1, 2, 3, 5) for h in hits)


def _artifact(acc: Account, pid: str, title: str, content: str) -> dict[str, Any]:
    r = acc.client.post(
        _u(pid, "/artifacts"),
        json={"type": "other", "title": title, "content": content},
        headers=acc.h,
    )
    assert r.status_code == 201, r.text
    return r.json()  # type: ignore[no-any-return]


def test_secret_scan_never_stores_the_secret_and_never_reads_hidden_artifacts(
    admin: Account,
) -> None:
    pid = str(make_project(admin)["id"])
    sec = join_role(admin, pid, "security_engineer")
    _artifact(admin, pid, "Runbook", f"deploy with {AWS} then done")
    hidden = _artifact(admin, pid, "Private notes", f"token: {GH}")
    admin.client.put(
        _u(pid, f"/artifacts/{hidden['id']}/permissions"),
        json=[
            {
                "subject_type": "role",
                "subject": "security_engineer",
                "action": "view",
                "effect": "deny",
            }
        ],
        headers=admin.h,
    )
    r = sec.client.post(_u(pid, "/security/scans/secrets"), headers=sec.h)
    assert r.status_code == 200 and r.json()["new"] == 1  # only what the scanner may read
    again = sec.client.post(_u(pid, "/security/scans/secrets"), headers=sec.h).json()
    assert (again["new"], again["existing"]) == (0, 1)
    found = sec.client.get(_u(pid, "/security/findings"), headers=sec.h).json()
    assert found["total"] == 1 and "Runbook" in found["items"][0]["location"]
    assert AWS not in str(found) and GH not in str(found)
    # A project manager sees both.
    assert admin.client.post(_u(pid, "/security/scans/secrets"), headers=admin.h).json()["new"] == 1


def test_findings_are_for_security_roles_and_accepting_risk_needs_a_reason(admin: Account) -> None:
    pid = str(make_project(admin)["id"])
    _artifact(admin, pid, "Runbook", f"key {AWS}")
    dev = join_role(admin, pid, "business_analyst")
    assert dev.client.post(_u(pid, "/security/scans/secrets"), headers=dev.h).status_code == 403
    assert dev.client.get(_u(pid, "/security/findings"), headers=dev.h).status_code == 403
    admin.client.post(_u(pid, "/security/scans/secrets"), headers=admin.h)
    fid = admin.client.get(_u(pid, "/security/findings"), headers=admin.h).json()["items"][0]["id"]
    no_reason = admin.client.patch(
        _u(pid, f"/security/findings/{fid}"), json={"status": "accepted_risk"}, headers=admin.h
    )
    assert no_reason.status_code == 400
    ok = admin.client.patch(
        _u(pid, f"/security/findings/{fid}"),
        json={"status": "fixed", "note": "rotated"},
        headers=admin.h,
    )
    assert ok.json()["status"] == "fixed"
    # Found again later: reopened rather than duplicated.
    again = admin.client.post(_u(pid, "/security/scans/secrets"), headers=admin.h).json()
    assert (again["reopened"], again["new"]) == (1, 0)


def test_manifest_parsing_and_osv_lookup() -> None:
    deps, skipped = dep_scan.parse_manifest(
        "requirements.txt",
        "flask==2.0.0\nrequests>=2\n-r other.txt\n# note\nDjango[argon2]==3.2.0\n",
    )
    assert [(d.name, d.version) for d in deps] == [
        ("flask", "2.0.0"),
        ("django", "3.2.0"),
    ] and skipped == 1
    npm, skipped = dep_scan.parse_manifest(
        "package.json", '{"dependencies": {"left-pad": "^1.3.0", "x": "latest"}}'
    )
    assert npm[0].approximate and skipped == 1
    with pytest.raises(dep_scan.ManifestError):
        dep_scan.parse_manifest("notes.md", "x")

    seen: list[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        if req.url.path == "/v1/querybatch":
            return httpx.Response(200, json={"results": [{"vulns": [{"id": "GHSA-1"}]}, {}]})
        return httpx.Response(
            200, json={"summary": "Bad thing", "database_specific": {"severity": "HIGH"}}
        )

    adv = dep_scan.lookup(deps, "https://osv.test", transport=httpx.MockTransport(handler))
    assert [(a.dep.name, a.id, a.severity) for a in adv] == [("flask", "GHSA-1", "high")]
    sent = seen[0].content.decode()
    assert "flask" in sent and "api_key" not in sent.lower()

    def down(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no")

    with pytest.raises(dep_scan.ScanUnavailable):
        dep_scan.lookup(deps, "https://osv.test", transport=httpx.MockTransport(down))


def test_dependency_scan_endpoint(admin: Account, monkeypatch: pytest.MonkeyPatch) -> None:
    pid = str(make_project(admin)["id"])
    monkeypatch.setattr(
        scanning.dep_scan,
        "lookup",
        lambda deps, url: [
            dep_scan.Advisory(deps[0], "GHSA-9", "Remote code execution", "critical")
        ],
    )
    r = admin.client.post(
        _u(pid, "/security/scans/dependencies"),
        json={"filename": "requirements.txt", "content": "flask==2.0.0\n"},
        headers=admin.h,
    )
    assert r.status_code == 200 and r.json()["new"] == 1 and "osv.dev" in r.json()["note"]
    bad = admin.client.post(
        _u(pid, "/security/scans/dependencies"),
        json={"filename": "a.md", "content": "x"},
        headers=admin.h,
    )
    assert bad.status_code == 400
    f = admin.client.get(_u(pid, "/security/findings"), headers=admin.h).json()["items"][0]
    assert f["severity"] == "critical" and f["source"] == "dependency_scan"


# ---- test management -------------------------------------------------------------------------------
def _req(acc: Account, pid: str, title: str) -> dict[str, Any]:
    r = acc.client.post(
        _u(pid, "/work-items"),
        json={"type": "requirement", "title": title, "requirement_kind": "functional"},
        headers=acc.h,
    )
    assert r.status_code == 201, r.text
    return r.json()  # type: ignore[no-any-return]


def test_cases_executions_bug_creation_and_coverage(admin: Account) -> None:
    pid = str(make_project(admin)["id"])
    covered, _uncovered = _req(admin, pid, "Pay by card"), _req(admin, pid, "Refunds")
    r = admin.client.post(
        _u(pid, "/test-cases"),
        json={
            "title": "Card payment succeeds",
            "requirement_id": covered["id"],
            "steps": ["Pay"],
            "expected": "Paid",
        },
        headers=admin.h,
    )
    assert r.status_code == 201 and r.json()["requirement_key"] == "BOOK-1"
    case = r.json()
    s0 = admin.client.get(_u(pid, "/quality/summary"), headers=admin.h).json()
    assert (s0["requirements"], s0["covered_requirements"], s0["pass_rate"]) == (2, 1, None)
    assert [u["title"] for u in s0["uncovered"]] == ["Refunds"] and s0["by_result"]["not_run"] == 1

    passed = admin.client.post(
        _u(pid, f"/test-cases/{case['id']}/executions"), json={"result": "pass"}, headers=admin.h
    )
    assert passed.status_code == 201
    bug_wrong = admin.client.post(
        _u(pid, f"/test-cases/{case['id']}/executions"),
        json={"result": "pass", "create_bug": True},
        headers=admin.h,
    )
    assert bug_wrong.status_code == 400
    failed = admin.client.post(
        _u(pid, f"/test-cases/{case['id']}/executions"),
        json={"result": "fail", "create_bug": True, "notes": "500 error", "build_ref": "b42"},
        headers=admin.h,
    )
    assert failed.status_code == 201 and failed.json()["bug_id"]
    s1 = admin.client.get(_u(pid, "/quality/summary"), headers=admin.h).json()
    assert s1["by_result"]["fail"] == 1 and s1["pass_rate"] == 0.0 and s1["open_bugs"] == 1
    hist = admin.client.get(_u(pid, f"/test-cases/{case['id']}/executions"), headers=admin.h).json()
    assert [h["result"] for h in hist] == ["fail", "pass"]
    admin.client.patch(
        _u(pid, f"/test-cases/{case['id']}"), json={"status": "retired"}, headers=admin.h
    )
    assert (
        admin.client.post(
            _u(pid, f"/test-cases/{case['id']}/executions"),
            json={"result": "pass"},
            headers=admin.h,
        ).status_code
        == 400
    )
    assert (
        admin.client.get(_u(pid, "/quality/summary"), headers=admin.h).json()["active_cases"] == 0
    )


def test_permissions_on_test_cases_and_summary_security_block(admin: Account) -> None:
    pid = str(make_project(admin)["id"])
    viewer = join_role(admin, pid, "viewer")
    assert (
        viewer.client.post(
            _u(pid, "/test-cases"), json={"title": "x y"}, headers=viewer.h
        ).status_code
        == 403
    )
    assert viewer.client.get(_u(pid, "/test-cases"), headers=viewer.h).status_code == 200
    assert (
        viewer.client.get(_u(pid, "/quality/summary"), headers=viewer.h).json()["security"] is None
    )
    assert admin.client.get(_u(pid, "/quality/summary"), headers=admin.h).json()["security"] == {
        "open_by_severity": {},
        "open_total": 0,
    }


def test_import_test_cases_from_a_testing_agent_run_is_idempotent(admin: Account) -> None:
    _register_model(admin)
    pid = str(make_project(admin)["id"])
    run_id = _run(admin, pid, "testing", task="Test the checkout").json()["id"]
    first = admin.client.post(
        _u(pid, "/test-cases/import"), json={"run_id": run_id}, headers=admin.h
    )
    assert first.status_code == 201 and len(first.json()) >= 1
    assert first.json()[0]["source"] == f"agent:{run_id}"
    second = admin.client.post(
        _u(pid, "/test-cases/import"), json={"run_id": run_id}, headers=admin.h
    )
    assert second.json() == []
    other = _run(admin, pid, "requirements").json()["id"]
    assert (
        admin.client.post(
            _u(pid, "/test-cases/import"), json={"run_id": other}, headers=admin.h
        ).status_code
        == 400
    )
