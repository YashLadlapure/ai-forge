# Custom SDLC model: training pipeline

Fine-tunes a small open model for three SDLC tasks (requirement → user story, story → test cases,
requirement quality review) and compares it with the untouched base model.

**Status:** the data pipeline, metrics and tests run on any machine. The training script and the
comparison against a real model have *not* been run in this repository: there is no licensed dataset yet
and nothing has been trained. No quality claim is made for any model.

## Hardware review
Development machine: laptop GPU with about 6 GB VRAM, 15.6 GB RAM, 45 GB free disk.
Full fine-tuning is out of reach. 4-bit QLoRA of a model around 1.5B parameters fits in about
4–5 GB with gradient checkpointing and batch size 1; 7B models do not fit. For larger models, rent a GPU
and reuse the same config with a different `base_model`.

## Model selection
Chosen: `Qwen/Qwen2.5-1.5B-Instruct`. It is small enough for this GPU, instruction-tuned, handles JSON
output reasonably, and is published under Apache-2.0. Before downloading, read the license on the model
card and record the date and URL in the model card for the trained version. Alternatives to compare if
results are weak: a 3B model on rented hardware.

## Workflow
1. Put licensed JSONL under `datasets/raw/` (format in `datasets/README.md`).
2. `python preprocessing/prepare_dataset.py datasets/raw/*.jsonl --out datasets/prepared`
   validates, scrubs emails and phone numbers, removes duplicates, splits 80/10/10 by id hash and writes
   `dataset_card.json` (sources, licenses, counts, content hash).
3. `pip install -r requirements-training.txt`, then
   `python training/train_lora.py --config configs/qlora_qwen2_5_1_5b.yaml`.
4. Serve base and tuned models behind any OpenAI-compatible endpoint (for example Ollama or vLLM) and run
   `evaluation/evaluate.py` for each; the second run takes `--baseline` to print deltas.
5. Fill in `model_cards/TEMPLATE.md`, store the adapter outside Git (object storage or a model hub), and
   register it with `POST /ai/model-versions` including the metrics. A version without recorded metrics
   cannot be marked candidate or promoted.
6. Point the platform at the served model with `AIFORGE_CUSTOM_LLM_BASE_URL`.

## Metrics
Schema validity (parsable JSON with the required keys), content F1 (token overlap with the reference),
and verdict accuracy for the quality task. They measure format and overlap, not whether the content is
good; keep human review in the loop.

## Tests
`pytest` from this folder covers validation, scrubbing, de-duplication, splitting and metrics.
