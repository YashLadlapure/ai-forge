"""The three SDLC tasks the custom model is trained on, and what a valid example looks like."""

from typing import Any

# task -> (instruction shown to the model, required keys of the JSON answer)
TASKS: dict[str, tuple[str, tuple[str, ...]]] = {
    "requirement_to_story": (
        "Turn the requirement into one user story. Reply with JSON: "
        '{"title", "as_a", "i_want", "so_that", "acceptance_criteria": [..]}.',
        ("title", "as_a", "i_want", "so_that", "acceptance_criteria"),
    ),
    "story_to_test_cases": (
        "Write test cases for the user story. Reply with JSON: "
        '{"test_cases": [{"title", "steps": [..], "expected"}]}.',
        ("test_cases",),
    ),
    "requirement_quality": (
        "Review the requirement for quality. Reply with JSON: "
        '{"verdict": "clear" | "ambiguous" | "incomplete", "issues": [..], "suggestion"}.',
        ("verdict", "issues", "suggestion"),
    ),
}

# Licenses a dataset may carry to be used for training. Anything else is rejected, not guessed at.
ALLOWED_LICENSES = frozenset(
    {"CC0-1.0", "CC-BY-4.0", "CC-BY-SA-4.0", "MIT", "Apache-2.0", "BSD-3-Clause", "project-owned"}
)

MAX_FIELD_CHARS = 6000


class InvalidExample(ValueError):
    pass


def validate_record(rec: dict[str, Any]) -> None:
    """Raise InvalidExample with a short reason if the record cannot be used."""
    for key in ("id", "task", "input", "output", "source", "license"):
        if key not in rec:
            raise InvalidExample(f"missing '{key}'")
    task = rec["task"]
    if task not in TASKS:
        raise InvalidExample(f"unknown task '{task}'")
    if not isinstance(rec["input"], str) or not rec["input"].strip():
        raise InvalidExample("empty input")
    out = rec["output"]
    if not isinstance(out, dict):
        raise InvalidExample("output must be a JSON object")
    missing = [k for k in TASKS[task][1] if k not in out]
    if missing:
        raise InvalidExample(f"output lacks {', '.join(missing)}")
    if len(rec["input"]) > MAX_FIELD_CHARS or len(str(out)) > MAX_FIELD_CHARS:
        raise InvalidExample("example is too long")
    if rec["license"] not in ALLOWED_LICENSES:
        raise InvalidExample(f"license '{rec['license']}' is not on the allow list")
