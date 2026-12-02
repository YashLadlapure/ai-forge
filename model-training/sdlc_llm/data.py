"""Dataset preparation: validate, scrub personal data, de-duplicate, split and describe."""

import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

from .schema import InvalidExample, validate_record

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_PHONE = re.compile(r"(?<!\w)\+?\d[\d\s().-]{8,}\d(?!\w)")
_WORD = re.compile(r"[a-z0-9]+")


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows = []
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if line.strip():
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{n}: invalid JSON ({exc.msg})") from None
    return rows


def scrub(text: str) -> str:
    """Replace email addresses and phone numbers. A first line of defence, not a guarantee."""
    return _PHONE.sub("[PHONE]", _EMAIL.sub("[EMAIL]", text))


def scrub_record(rec: dict[str, Any]) -> dict[str, Any]:
    out = json.loads(scrub(json.dumps(rec, ensure_ascii=False)))
    return out  # type: ignore[no-any-return]


def _shingles(text: str, n: int = 3) -> set[str]:
    words = _WORD.findall(text.lower())
    return {" ".join(words[i : i + n]) for i in range(max(len(words) - n + 1, 1))}


def _key(rec: dict[str, Any]) -> str:
    return rec["task"] + "|" + " ".join(_WORD.findall(rec["input"].lower()))


def deduplicate(rows: list[dict[str, Any]], threshold: float = 0.9) -> tuple[list[dict[str, Any]], int]:
    """Drop exact duplicates (ignoring case and punctuation) and near duplicates of the same task."""
    kept: list[dict[str, Any]] = []
    seen: set[str] = set()
    sigs: dict[str, list[set[str]]] = {}
    dropped = 0
    for rec in rows:
        key = _key(rec)
        sh = _shingles(rec["input"])
        near = any(
            len(sh & o) / len(sh | o) >= threshold for o in sigs.get(rec["task"], [])
        )
        if key in seen or near:
            dropped += 1
            continue
        seen.add(key)
        sigs.setdefault(rec["task"], []).append(sh)
        kept.append(rec)
    return kept, dropped


def split(
    rows: list[dict[str, Any]], val: float = 0.1, test: float = 0.1
) -> dict[str, list[dict[str, Any]]]:
    """Deterministic split by a hash of the example id, so a record never moves between splits."""
    out: dict[str, list[dict[str, Any]]] = {"train": [], "validation": [], "test": []}
    for rec in rows:
        bucket = int(hashlib.sha256(str(rec["id"]).encode()).hexdigest(), 16) % 1000 / 1000
        name = "test" if bucket < test else "validation" if bucket < test + val else "train"
        out[name].append(rec)
    return out


def prepare(
    paths: list[Path], val: float = 0.1, test: float = 0.1
) -> tuple[dict[str, list[dict[str, Any]]], dict[str, Any]]:
    """Run the full pipeline and return (splits, dataset card)."""
    raw: list[dict[str, Any]] = []
    for p in paths:
        raw += load_jsonl(p)
    rejected: Counter[str] = Counter()
    valid: list[dict[str, Any]] = []
    ids: set[str] = set()
    for rec in raw:
        try:
            validate_record(rec)
            if rec["id"] in ids:
                raise InvalidExample("duplicate id")
        except InvalidExample as exc:
            rejected[str(exc)] += 1
            continue
        ids.add(rec["id"])
        valid.append(scrub_record(rec))
    unique, dup = deduplicate(valid)
    splits = split(unique, val, test)
    card = {
        "sources": sorted({r["source"] for r in unique}),
        "licenses": dict(Counter(r["license"] for r in unique)),
        "raw_examples": len(raw),
        "rejected": dict(rejected),
        "duplicates_removed": dup,
        "examples": len(unique),
        "per_task": dict(Counter(r["task"] for r in unique)),
        "splits": {k: len(v) for k, v in splits.items()},
        "content_sha256": hashlib.sha256(
            json.dumps(unique, sort_keys=True, ensure_ascii=False).encode()
        ).hexdigest(),
    }
    return splits, card


def write_splits(splits: dict[str, list[dict[str, Any]]], card: dict[str, Any], out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for name, rows in splits.items():
        (out / f"{name}.jsonl").write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8"
        )
    (out / "dataset_card.json").write_text(json.dumps(card, indent=2), encoding="utf-8")
