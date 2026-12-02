# Model card: <name>

- **Base model:** <name, revision> — license: <license, verified on <date> at <url>>
- **Method:** QLoRA, config `configs/<file>.yaml`, seed <n>
- **Adapter location:** <artifact store path>, sha256 <hash>
- **Dataset:** <dataset card content_sha256>, sources and licenses listed in `dataset_card.json`
- **Hardware and time:** <GPU, VRAM, wall-clock>

## Intended use
Drafting and reviewing SDLC text (user stories, test cases, requirement quality notes). Output is always a
draft for human review.

## Evaluation (held-out test split, same prompts for base and tuned)
| Metric | Base | Tuned | Delta |
|---|---|---|---|
| Schema validity | | | |
| Content F1 | | | |
| Verdict accuracy | | | |

## Limits
<Known failures, languages, input lengths, anything not evaluated.>

## Registration
Register in the platform with `POST /ai/model-versions` and paste these metrics into `eval_metrics`.
A version cannot be marked candidate or promoted without them.
