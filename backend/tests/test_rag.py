import io
from typing import Any

import httpx
import pytest
from docx import Document

from app.orchestration.providers import CustomProvider, GenerateRequest
from app.rag.chunking import chunk_text
from app.rag.embeddings import HashEmbedder
from app.rag.extract import ExtractionError, extract_text
from tests.conftest import Account, invite_and_join, make_project, register


def _u(pid: str, tail: str = "") -> str:
    return f"/api/v1/projects/{pid}{tail}"


def _art(acc: Account, pid: str, title: str, content: str, type_: str = "prd") -> dict[str, Any]:
    r = acc.client.post(
        _u(pid, "/artifacts"),
        json={"type": type_, "title": title, "content": content},
        headers=acc.h,
    )
    assert r.status_code == 201, r.text
    return r.json()  # type: ignore[no-any-return]


def _approve(acc: Account, pid: str, art_id: str) -> None:
    sub = acc.client.post(_u(pid, f"/artifacts/{art_id}/submit"), headers=acc.h)
    assert sub.status_code == 200, sub.text
    pending = acc.client.get("/api/v1/approvals?status=pending", headers=acc.h).json()["items"]
    req = next(a for a in pending if a["artifact_id"] == art_id)
    r = acc.client.post(f"/api/v1/approvals/{req['id']}/approve", json={}, headers=acc.h)
    assert r.status_code == 200, r.text


def _project(acc: Account) -> str:
    return str(make_project(acc)["id"])


def _search(acc: Account, pid: str, q: str, **extra: object) -> list[dict[str, Any]]:
    r = acc.client.post(_u(pid, "/rag/search"), json={"query": q, **extra}, headers=acc.h)
    assert r.status_code == 200, r.text
    return r.json()  # type: ignore[no-any-return]


BOOKING = "# Booking\n\nGuests book rooms online and pay by credit card at checkout."
HR = "# Payroll\n\nEmployees receive salary slips every month by email."


# ---- chunking, extraction, embeddings ------------------------------------------------------------
def test_chunking_follows_headings_and_limits_size() -> None:
    text = (
        "# Title\n\nIntro.\n\n## Auth\n\n"
        + ("Users sign in with email. " * 80)
        + "\n\n## Pay\n\nCards."
    )
    chunks = chunk_text(text, max_chars=500, overlap=60)
    assert [c.heading for c in chunks][0] == "Title"
    assert any(c.heading == "Title > Auth" for c in chunks)
    assert chunks[-1].heading == "Title > Pay" and chunks[-1].text == "Cards."
    assert all(len(c.text) <= 500 + 80 for c in chunks)
    assert [c.position for c in chunks] == list(range(len(chunks)))
    assert chunk_text("") == [] and chunk_text("   \n\n ") == []


def test_chunking_does_not_treat_code_comments_as_headings() -> None:
    chunks = chunk_text("# Real\n\n```\n# not a heading\nx = 1\n```\n")
    assert len(chunks) == 1 and "# not a heading" in chunks[0].text


def test_hash_embedder_is_deterministic_and_ranks_shared_words() -> None:
    e = HashEmbedder()
    a, b, c = e.embed(["guests pay by card", "pay by card at checkout", "salary slips monthly"])
    assert e.embed(["guests pay by card"])[0] == a
    dot = lambda x, y: sum(p * q for p, q in zip(x, y, strict=True))  # noqa: E731
    assert dot(a, b) > dot(a, c) and abs(dot(a, a) - 1) < 1e-9


def test_extract_text_and_docx_and_rejections() -> None:
    assert extract_text("n.md", b"# Hi\n\ntext") == "# Hi\n\ntext"
    doc = Document()
    doc.add_heading("Scope", level=1)
    doc.add_paragraph("Rooms can be booked.")
    buf = io.BytesIO()
    doc.save(buf)
    out = extract_text("spec.docx", buf.getvalue())
    assert out.startswith("# Scope") and "Rooms can be booked." in out
    for name, data in [
        ("a.exe", b"x"),
        ("a.txt", b"\x00\x01"),
        ("a.pdf", b"not a pdf"),
        ("a.docx", b"nope"),
        ("e.txt", b"  "),
    ]:
        with pytest.raises(ExtractionError):
            extract_text(name, data)


def test_extract_pdf() -> None:
    stream = b"BT /F1 12 Tf 20 100 Td (Retrieval works) Tj ET"
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    pdf = b"%PDF-1.4\n"
    offsets = []
    for i, o in enumerate(objs, 1):
        offsets.append(len(pdf))
        pdf += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    xref = len(pdf)
    pdf += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    pdf += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    pdf += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % (len(objs) + 1, xref)
    assert "Retrieval works" in extract_text("doc.pdf", pdf)


# ---- documents ------------------------------------------------------------------------------------
def test_import_document_creates_an_artifact(admin: Account) -> None:
    pid = _project(admin)
    r = admin.client.post(
        _u(pid, "/documents"),
        files={"file": ("brief.md", BOOKING.encode(), "text/markdown")},
        data={"type": "vision", "title": "Booking brief"},
        headers=admin.h,
    )
    assert r.status_code == 201, r.text
    assert r.json()["type"] == "vision" and r.json()["title"] == "Booking brief"
    got = admin.client.get(_u(pid, f"/artifacts/{r.json()['id']}"), headers=admin.h).json()
    assert "pay by credit card" in got["content"]


def test_import_document_validation_and_permissions(admin: Account) -> None:
    pid = _project(admin)
    bad = admin.client.post(
        _u(pid, "/documents"), files={"file": ("x.exe", b"MZ")}, headers=admin.h
    )
    assert bad.status_code == 400 and bad.json()["error"]["code"] == "unreadable_document"
    wrong = admin.client.post(
        _u(pid, "/documents"),
        files={"file": ("a.txt", b"hello")},
        data={"type": "nope"},
        headers=admin.h,
    )
    assert wrong.status_code == 400
    viewer = invite_and_join(admin, "view@acme.io")
    admin.client.post(
        _u(pid, "/members"), json={"user_id": viewer.user_id, "roles": ["viewer"]}, headers=admin.h
    )
    denied = viewer.client.post(
        _u(pid, "/documents"), files={"file": ("a.txt", b"hello")}, headers=viewer.h
    )
    assert denied.status_code == 403
    big = admin.client.post(
        _u(pid, "/documents"), files={"file": ("a.txt", b"a" * 5_100_000)}, headers=admin.h
    )
    assert big.status_code == 413


# ---- retrieval ------------------------------------------------------------------------------------
def test_search_returns_only_approved_content_by_default(admin: Account) -> None:
    pid = _project(admin)
    approved = _art(admin, pid, "Booking spec", BOOKING)
    _approve(admin, pid, approved["id"])
    _art(admin, pid, "Draft payroll", HR)
    hits = _search(admin, pid, "how do guests pay for rooms")
    assert [h["artifact_title"] for h in hits] == ["Booking spec"]
    assert hits[0]["version"] == 1 and hits[0]["heading"] == "Booking" and hits[0]["score"] > 0
    drafts = _search(admin, pid, "salary slips", approved_only=False)
    assert drafts and drafts[0]["artifact_title"] == "Draft payroll"
    assert _search(admin, pid, "salary slips") == []  # draft not visible to default retrieval


def test_search_ranks_the_relevant_document_first(admin: Account) -> None:
    pid = _project(admin)
    for title, body in [("Booking spec", BOOKING), ("Payroll spec", HR)]:
        _approve(admin, pid, _art(admin, pid, title, body)["id"])
    assert _search(admin, pid, "salary slips by email")[0]["artifact_title"] == "Payroll spec"
    assert _search(admin, pid, "pay by credit card")[0]["artifact_title"] == "Booking spec"


def test_index_follows_new_versions(admin: Account) -> None:
    pid = _project(admin)
    art = _art(admin, pid, "Booking spec", BOOKING)
    _approve(admin, pid, art["id"])
    assert _search(admin, pid, "refund policy") == []
    # A new draft version is searchable as a draft, while the approved version stays what agents see.
    admin.client.post(
        _u(pid, f"/artifacts/{art['id']}/revisions"),
        json={"base_version": 1, "content": BOOKING + "\n\n## Refunds\n\nRefund policy: 14 days."},
        headers=admin.h,
    )
    assert _search(admin, pid, "refund policy") == []
    drafts = _search(admin, pid, "refund policy", approved_only=False)
    assert drafts and drafts[0]["version"] == 2
    assert _search(admin, pid, "pay by credit card")[0]["version"] == 1


def test_archived_artifacts_leave_the_index(admin: Account) -> None:
    pid = _project(admin)
    art = _art(admin, pid, "Booking spec", BOOKING)
    _approve(admin, pid, art["id"])
    assert _search(admin, pid, "credit card")
    assert (
        admin.client.delete(_u(pid, f"/artifacts/{art['id']}"), headers=admin.h).status_code == 204
    )
    assert _search(admin, pid, "credit card") == []


def test_retrieval_respects_artifact_deny_rules_and_membership(admin: Account) -> None:
    pid = _project(admin)
    qa = invite_and_join(admin, "qa@acme.io")
    admin.client.post(
        _u(pid, "/members"), json={"user_id": qa.user_id, "roles": ["qa_engineer"]}, headers=admin.h
    )
    secret = _art(
        admin, pid, "Security findings", "# Findings\n\nThe admin password rotation is broken."
    )
    _approve(admin, pid, secret["id"])
    assert _search(qa, pid, "password rotation")  # visible until denied
    admin.client.put(
        _u(pid, f"/artifacts/{secret['id']}/permissions"),
        json=[
            {"subject_type": "role", "subject": "qa_engineer", "action": "view", "effect": "deny"}
        ],
        headers=admin.h,
    )
    assert _search(qa, pid, "password rotation") == []
    assert _search(admin, pid, "password rotation")  # the owner is never locked out
    outsider = register(admin.client, "out@else.io", org="Else")
    assert (
        outsider.client.post(
            _u(pid, "/rag/search"), json={"query": "password"}, headers=outsider.h
        ).status_code
        == 404
    )


def test_status_and_reindex(admin: Account) -> None:
    pid = _project(admin)
    _approve(admin, pid, _art(admin, pid, "Booking spec", BOOKING)["id"])
    before = admin.client.get(_u(pid, "/rag/status"), headers=admin.h).json()
    assert before["pending_documents"] == 1 and before["embed_model"].startswith("hash:")
    _search(admin, pid, "booking")
    after = admin.client.get(_u(pid, "/rag/status"), headers=admin.h).json()
    assert (
        after["pending_documents"] == 0 and after["indexed_documents"] == 1 and after["chunks"] >= 1
    )
    assert (
        admin.client.post(_u(pid, "/rag/reindex"), headers=admin.h).json()["chunks"]
        == after["chunks"]
    )
    dev = invite_and_join(admin, "dev@acme.io")
    admin.client.post(
        _u(pid, "/members"), json={"user_id": dev.user_id, "roles": ["developer"]}, headers=admin.h
    )
    assert dev.client.post(_u(pid, "/rag/reindex"), headers=dev.h).status_code == 403


def test_evaluation_records_recall_and_mrr(admin: Account) -> None:
    pid = _project(admin)
    b = _art(admin, pid, "Booking spec", BOOKING)
    h = _art(admin, pid, "Payroll spec", HR)
    _approve(admin, pid, b["id"])
    _approve(admin, pid, h["id"])
    r = admin.client.post(
        _u(pid, "/rag/evaluations"),
        json={
            "k": 3,
            "cases": [
                {"question": "how do guests pay by card", "expected_artifact_ids": [b["id"]]},
                {"question": "monthly salary slips", "expected_artifact_ids": [h["id"]]},
                {"question": "quantum entanglement", "expected_artifact_ids": [b["id"]]},
            ],
        },
        headers=admin.h,
    )
    assert r.status_code == 201, r.text
    ev = r.json()
    assert ev["case_count"] == 3 and ev["recall_at_k"] == pytest.approx(2 / 3)
    assert ev["mrr"] == pytest.approx(2 / 3) and ev["cases"][2]["recall"] == 0
    listed = admin.client.get(_u(pid, "/rag/evaluations"), headers=admin.h).json()
    assert listed["total"] == 1 and listed["items"][0]["id"] == ev["id"]
    bad = admin.client.post(
        _u(pid, "/rag/evaluations"),
        json={
            "cases": [
                {
                    "question": "x?",
                    "expected_artifact_ids": ["00000000-0000-0000-0000-000000000001"],
                }
            ]
        },
        headers=admin.h,
    )
    assert bad.status_code == 404


# ---- agents use project memory --------------------------------------------------------------------
def test_agent_prompt_includes_approved_memory_and_records_sources(
    admin: Account, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.core.config import get_settings
    from app.orchestration.providers import DemoProvider
    from app.orchestration.router import ModelRouter
    from tests.test_ai import Scripted, _register_model, _run

    spy = Scripted("demo", [])
    router = ModelRouter({"demo": spy}, get_settings(), sleep=lambda _: None)
    monkeypatch.setattr("app.orchestration.runner.get_router", lambda: router)
    monkeypatch.setattr("app.services.ai.get_router", lambda: router)
    del DemoProvider
    _register_model(admin)
    pid = _project(admin)
    _approve(admin, pid, _art(admin, pid, "Booking spec", BOOKING)["id"])
    _art(admin, pid, "Draft payroll", HR)

    run_id = _run(admin, pid, task="Plan how guests pay by credit card").json()["id"]
    run = admin.client.get(_u(pid, f"/agent-runs/{run_id}"), headers=admin.h).json()
    assert run["status"] == "succeeded" and run["use_memory"] is True
    assert [c["title"] for c in run["context_refs"]] == ["Booking spec"]
    assert "Approved project memory (source: Booking spec v1 > Booking)" in spy.calls[0].user
    assert "Draft payroll" not in spy.calls[0].user  # unapproved content is not memory

    off = _run(
        admin, pid, task="Plan how guests pay by credit card", use_project_memory=False
    ).json()["id"]
    run2 = admin.client.get(_u(pid, f"/agent-runs/{off}"), headers=admin.h).json()
    assert run2["context_refs"] is None and "project memory" not in spy.calls[-1].user


# ---- fine-tuned model versions and the custom provider --------------------------------------------
VERSION = {
    "name": "sdlc-qwen",
    "version": "0.1",
    "base_model": "Qwen/Qwen2.5-1.5B-Instruct",
    "license": "Apache-2.0",
    "training_config": {"method": "qlora", "epochs": 3},
    "dataset_card": {"examples": 120},
}


def test_model_versions_need_recorded_evaluation_before_promotion(admin: Account) -> None:
    r = admin.client.post("/api/v1/ai/model-versions", json=VERSION, headers=admin.h)
    assert r.status_code == 201, r.text
    vid = r.json()["id"]
    assert r.json()["status"] == "registered" and r.json()["eval_metrics"] is None
    assert (
        admin.client.post("/api/v1/ai/model-versions", json=VERSION, headers=admin.h).status_code
        == 409
    )
    no = admin.client.patch(
        f"/api/v1/ai/model-versions/{vid}", json={"status": "promoted"}, headers=admin.h
    )
    assert no.status_code == 400 and no.json()["error"]["code"] == "evaluation_required"
    ok = admin.client.patch(
        f"/api/v1/ai/model-versions/{vid}",
        json={
            "eval_metrics": {"schema_validity": 0.9, "baseline": {"schema_validity": 0.7}},
            "status": "promoted",
        },
        headers=admin.h,
    )
    assert ok.status_code == 200 and ok.json()["status"] == "promoted"
    member = invite_and_join(admin, "m@acme.io")
    assert member.client.get("/api/v1/ai/model-versions", headers=member.h).status_code == 200
    assert (
        member.client.post(
            "/api/v1/ai/model-versions", json={**VERSION, "version": "0.2"}, headers=member.h
        ).status_code
        == 403
    )


def test_custom_provider_uses_openai_format_without_requiring_a_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.core.config import Settings

    assert CustomProvider(Settings(custom_llm_base_url="")).status().configured is False
    seen: dict[str, Any] = {}

    def post(url: str, **kw: Any) -> httpx.Response:
        seen.update(url=url, **kw)
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": "{}"}}],
                "usage": {"prompt_tokens": 1, "completion_tokens": 2},
            },
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(httpx, "post", post)
    p = CustomProvider(Settings(custom_llm_base_url="http://localhost:8001/v1"))
    r = p.generate(GenerateRequest("sdlc-qwen", "s", "u", {"type": "object"}))
    assert r.tokens_out == 2 and seen["url"] == "http://localhost:8001/v1/chat/completions"
    assert "max_tokens" in seen["json"] and seen["headers"] == {}
