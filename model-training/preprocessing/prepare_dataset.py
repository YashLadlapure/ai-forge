"""Validate, scrub, de-duplicate and split raw JSONL into train/validation/test.

    python preprocessing/prepare_dataset.py datasets/raw/*.jsonl --out datasets/prepared
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sdlc_llm.data import prepare, write_splits  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("inputs", nargs="+", type=Path)
    ap.add_argument("--out", type=Path, default=Path("datasets/prepared"))
    ap.add_argument("--val", type=float, default=0.1)
    ap.add_argument("--test", type=float, default=0.1)
    args = ap.parse_args()
    splits, card = prepare(args.inputs, args.val, args.test)
    write_splits(splits, card, args.out)
    print(json.dumps(card, indent=2))


if __name__ == "__main__":
    main()
