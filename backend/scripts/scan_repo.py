"""Scan every tracked text file for credentials. Exit code 1 if anything is found.

    python backend/scripts/scan_repo.py            (run from the repository root)

Uses the same rules as the in-app secret scan. Hits print the file, line and rule only.
"""

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.scanning.secrets import scan_text  # noqa: E402

SKIP_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".ico", ".pdf", ".docx", ".woff", ".woff2", ".lock"}
SKIP_NAMES = {"package-lock.json"}
MAX_BYTES = 1_000_000


def main() -> int:
    files = subprocess.run(
        ["git", "ls-files"], capture_output=True, text=True, check=True  # noqa: S607
    ).stdout.splitlines()
    found = 0
    for name in files:
        p = Path(name)
        if p.suffix.lower() in SKIP_SUFFIXES or p.name in SKIP_NAMES or not p.is_file():
            continue
        if p.stat().st_size > MAX_BYTES:
            continue
        try:
            text = p.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for h in scan_text(text):
            found += 1
            print(f"{name}:{h.line}: {h.title} ({h.rule})")
    print(f"{found} potential secret(s) in {len(files)} tracked files")
    return 1 if found else 0


if __name__ == "__main__":
    raise SystemExit(main())
