"""Evaluation metrics. All of them are computed from model replies against held-out references."""

import json
import re
from typing import Any

from .schema import TASKS

_WORD = re.compile(r"[a-z0-9]+")


def parse_reply(text: str) -> dict[str, Any] | None:
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, dict) else None


def token_f1(pred: str, ref: str) -> float:
    p, r = _WORD.findall(pred.lower()), _WORD.findall(ref.lower())
    if not p or not r:
        return 0.0
    common = sum(min(p.count(w), r.count(w)) for w in set(p))
    if common == 0:
        return 0.0
    precision, recall = common / len(p), common / len(r)
    return 2 * precision * recall / (precision + recall)


def score_example(task: str, reply: str, reference: dict[str, Any]) -> dict[str, float]:
    """schema_valid: parsable and has the required keys. content_f1: token overlap with the reference."""
    parsed = parse_reply(reply)
    valid = parsed is not None and all(k in parsed for k in TASKS[task][1])
    f1 = token_f1(json.dumps(parsed, sort_keys=True), json.dumps(reference, sort_keys=True)) if valid else 0.0
    exact = float(
        task == "requirement_quality" and valid and parsed is not None and parsed.get("verdict") == reference.get("verdict")
    )
    return {"schema_valid": float(valid), "content_f1": f1, "verdict_match": exact}


def aggregate(scores: list[tuple[str, dict[str, float]]]) -> dict[str, Any]:
    n = len(scores)
    if n == 0:
        return {"examples": 0}
    out: dict[str, Any] = {
        "examples": n,
        "schema_validity": sum(s["schema_valid"] for _, s in scores) / n,
        "content_f1": sum(s["content_f1"] for _, s in scores) / n,
    }
    quality = [s for t, s in scores if t == "requirement_quality"]
    if quality:
        out["verdict_accuracy"] = sum(s["verdict_match"] for s in quality) / len(quality)
    return out
