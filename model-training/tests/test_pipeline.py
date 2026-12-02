import json
from pathlib import Path

import pytest

from sdlc_llm import data, metrics
from sdlc_llm.schema import InvalidExample, validate_record

SAMPLE = Path(__file__).resolve().parents[1] / "datasets" / "sample" / "sample.jsonl"


def rec(**kw):
    base = {
        "id": "x1", "task": "requirement_quality", "input": "Data should be secure.",
        "output": {"verdict": "ambiguous", "issues": ["vague"], "suggestion": "be specific"},
        "source": "t", "license": "project-owned",
    }
    return {**base, **kw}


def test_validate_accepts_good_and_rejects_bad():
    validate_record(rec())
    with pytest.raises(InvalidExample, match="license"):
        validate_record(rec(license="proprietary"))
    with pytest.raises(InvalidExample, match="unknown task"):
        validate_record(rec(task="nope"))
    with pytest.raises(InvalidExample, match="lacks"):
        validate_record(rec(output={"verdict": "clear"}))
    with pytest.raises(InvalidExample, match="empty input"):
        validate_record(rec(input="  "))


def test_scrub_removes_contact_details():
    out = data.scrub("mail a.b@corp.com or call +91 98765 43210 now")
    assert "corp.com" not in out and "98765" not in out


def test_dedup_exact_and_near():
    a = rec(id="a", input="Users can reset their password by email link.")
    b = rec(id="b", input="users can reset their PASSWORD by email link!")
    c = rec(id="c", input="The system exports quarterly financial reports as PDF files.")
    kept, dropped = data.deduplicate([a, b, c])
    assert [r["id"] for r in kept] == ["a", "c"] and dropped == 1


def test_split_is_deterministic_and_disjoint():
    rows = [rec(id=f"id{i}", input=f"requirement number {i} about topic {i * 7}") for i in range(300)]
    s1, s2 = data.split(rows), data.split(rows)
    assert s1 == s2
    ids = [r["id"] for part in s1.values() for r in part]
    assert len(ids) == len(set(ids)) == 300
    assert len(s1["train"]) > len(s1["validation"]) > 0


def test_prepare_sample_and_card(tmp_path):
    splits, card = data.prepare([SAMPLE])
    assert card["examples"] == 12 and card["rejected"] == {}
    assert card["licenses"] == {"project-owned": 12}
    data.write_splits(splits, card, tmp_path)
    assert json.loads((tmp_path / "dataset_card.json").read_text())["examples"] == 12


def test_prepare_counts_rejections(tmp_path):
    f = tmp_path / "d.jsonl"
    f.write_text(json.dumps(rec()) + "\n" + json.dumps(rec(id="y", license="x")) + "\n")
    _, card = data.prepare([f])
    assert card["examples"] == 1 and sum(card["rejected"].values()) == 1


def test_metrics():
    ref = {"verdict": "clear", "issues": [], "suggestion": "No change needed."}
    good = metrics.score_example("requirement_quality", '```json\n' + json.dumps(ref) + '\n```', ref)
    assert good == {"schema_valid": 1.0, "content_f1": 1.0, "verdict_match": 1.0}
    bad = metrics.score_example("requirement_quality", "not json", ref)
    assert bad["schema_valid"] == 0.0 and bad["content_f1"] == 0.0
    agg = metrics.aggregate([("requirement_quality", good), ("requirement_quality", bad)])
    assert agg["schema_validity"] == 0.5 and agg["verdict_accuracy"] == 0.5
