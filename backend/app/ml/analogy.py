"""Analogy-based prediction: estimate an item from the most similar items that already have an outcome.

Pure Python, no training step, no stored model, and every prediction can show the items it came from.
Similarity is lexical (shared words and word pairs), so it finds items that are worded alike, not
items that mean the same thing. A model is only reported as reliable when, on the project's own
history, it beats the naive baseline in leave-one-out testing.
"""

import math
import re
from collections import Counter
from dataclasses import dataclass
from statistics import median
from typing import Literal

_WORD = re.compile(r"[a-z0-9]+")
MIN_EXAMPLES = 20
MAX_EXAMPLES = 300
K = 5
POINT_SCALE = (1, 2, 3, 5, 8, 13, 21)

Vector = dict[str, float]
Kind = Literal["regression", "binary"]


def vectorize(text: str) -> Vector:
    words = _WORD.findall(text.lower())
    counts = Counter(words + [f"{a} {b}" for a, b in zip(words, words[1:], strict=False)])
    norm = math.sqrt(sum(c * c for c in counts.values()))
    return {w: c / norm for w, c in counts.items()} if norm else {}


def cosine(a: Vector, b: Vector) -> float:
    if len(a) > len(b):
        a, b = b, a
    return sum(v * b[w] for w, v in a.items() if w in b)


@dataclass(frozen=True)
class Example:
    ref: str  # an id the caller can map back to an item
    vector: Vector
    label: float


@dataclass(frozen=True)
class Neighbour:
    ref: str
    label: float
    similarity: float


def _neighbours(target: Vector, examples: list[Example], k: int = K) -> list[Neighbour]:
    scored = [Neighbour(e.ref, e.label, cosine(target, e.vector)) for e in examples]
    scored = [n for n in scored if n.similarity > 0]
    return sorted(scored, key=lambda n: -n.similarity)[:k]


def _weighted_median(pairs: list[tuple[float, float]]) -> float:
    pairs = sorted(pairs)
    half = sum(w for _, w in pairs) / 2
    acc = 0.0
    for value, w in pairs:
        acc += w
        if acc >= half:
            return value
    return pairs[-1][0]


def predict(kind: Kind, target: Vector, examples: list[Example]) -> tuple[float, list[Neighbour]]:
    """Return (value, neighbours). With no similar item, fall back to the plain baseline."""
    near = _neighbours(target, examples)
    if not near:
        return baseline(kind, [e.label for e in examples]), []
    if kind == "binary":
        total = sum(n.similarity for n in near)
        return sum(n.label * n.similarity for n in near) / total, near
    return _weighted_median([(n.label, n.similarity) for n in near]), near


def baseline(kind: Kind, labels: list[float]) -> float:
    return sum(labels) / len(labels) if kind == "binary" else float(median(labels))


@dataclass(frozen=True)
class Evaluation:
    kind: Kind
    n: int
    metric: str  # mae (regression) or brier (binary); lower is better for both
    model_error: float | None
    baseline_error: float | None
    reliable: bool
    reason: str


def evaluate(kind: Kind, examples: list[Example]) -> Evaluation:
    """Leave-one-out: predict each example from all the others and compare with the baseline."""
    metric = "mae" if kind == "regression" else "brier"
    n = len(examples)
    if n < MIN_EXAMPLES:
        return Evaluation(
            kind,
            n,
            metric,
            None,
            None,
            False,
            f"Needs at least {MIN_EXAMPLES} finished items; has {n}.",
        )
    model_err = base_err = 0.0
    for i, e in enumerate(examples):
        rest = examples[:i] + examples[i + 1 :]
        pred, _ = predict(kind, e.vector, rest)
        base = baseline(kind, [x.label for x in rest])
        model_err += abs(pred - e.label) if kind == "regression" else (pred - e.label) ** 2
        base_err += abs(base - e.label) if kind == "regression" else (base - e.label) ** 2
    model_err, base_err = model_err / n, base_err / n
    ok = model_err < base_err
    reason = (
        "Beats the baseline on this project's own history."
        if ok
        else "Does not beat the baseline on this project's history; treat the figure as a guess."
    )
    return Evaluation(kind, n, metric, round(model_err, 4), round(base_err, 4), ok, reason)


def nearest_points(value: float) -> int:
    return min(POINT_SCALE, key=lambda p: abs(p - value))
