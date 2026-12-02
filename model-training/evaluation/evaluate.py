"""Score a model on the held-out test split through any OpenAI-compatible endpoint.

Run it once for the base model and once for the fine-tuned model with the same test file, then
compare. Nothing here estimates a score: every number comes from replies this script received.

    python evaluation/evaluate.py --test datasets/prepared/test.jsonl \
        --base-url http://localhost:11434/v1 --model qwen2.5:1.5b-instruct --out results_base.json
    python evaluation/evaluate.py --test datasets/prepared/test.jsonl \
        --base-url http://localhost:8001/v1 --model sdlc-qwen --baseline results_base.json --out results_tuned.json
"""

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sdlc_llm.data import load_jsonl  # noqa: E402
from sdlc_llm.metrics import aggregate, score_example  # noqa: E402
from sdlc_llm.schema import TASKS  # noqa: E402


def ask(base_url: str, model: str, key: str | None, task: str, text: str) -> tuple[str, float]:
    started = time.perf_counter()
    r = httpx.post(
        f"{base_url.rstrip('/')}/chat/completions",
        json={
            "model": model,
            "temperature": 0,
            "max_tokens": 700,
            "messages": [
                {"role": "system", "content": TASKS[task][0]},
                {"role": "user", "content": text},
            ],
        },
        headers={"Authorization": f"Bearer {key}"} if key else {},
        timeout=120,
    )
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"] or "", time.perf_counter() - started


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--test", type=Path, required=True)
    ap.add_argument("--base-url", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--api-key", default=None)
    ap.add_argument("--baseline", type=Path, default=None, help="results file of the base model")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    rows = load_jsonl(args.test)
    scores: list[tuple[str, dict[str, float]]] = []
    latencies: list[float] = []
    for rec in rows:
        reply, seconds = ask(args.base_url, args.model, args.api_key, rec["task"], rec["input"])
        scores.append((rec["task"], score_example(rec["task"], reply, rec["output"])))
        latencies.append(seconds)
    result: dict[str, Any] = {
        "model": args.model,
        "test_file": args.test.name,
        **aggregate(scores),
        "mean_latency_s": round(sum(latencies) / max(len(latencies), 1), 3),
    }
    if args.baseline:
        base = json.loads(args.baseline.read_text(encoding="utf-8"))
        result["baseline"] = base
        result["delta"] = {
            k: round(result[k] - base[k], 4)
            for k in ("schema_validity", "content_f1", "verdict_accuracy")
            if k in result and k in base
        }
    args.out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
