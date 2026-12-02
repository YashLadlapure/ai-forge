# Datasets

Raw and prepared data stay out of Git (see the root `.gitignore`); only `sample/` is tracked.

## What is accepted
`preprocessing/prepare_dataset.py` takes JSONL, one record per line:
`{"id", "task", "input", "output", "source", "license"}`. Tasks: `requirement_to_story`,
`story_to_test_cases`, `requirement_quality`. Records with an unknown task, missing output keys, or a
license not in `sdlc_llm/schema.py::ALLOWED_LICENSES` are rejected and counted in the dataset card.

## Licensing procedure
1. Record the source URL and the license text you read, per source, in your own notes.
2. Use only data you may train on: project-owned text, or sources under an allow-listed license.
3. Never copy an unlicensed or scraped-without-permission corpus in. If a license is unclear, leave it out.

## Sample
`sample/sample.jsonl` is a small hand-written file for tests and a smoke run. It is far too small to
train a useful model.
