# Phase 5 implementation decisions: custom model pipeline and project memory (RAG)

| ID | Decision | Reason / consequence |
|---|---|---|
| ADR-032 | Project memory is built from artifacts. The index is keyed by (artifact, version) and stores a content hash and the embedding model identity. | One source of truth: versions, approvals and access rules already exist. A changed hash or embedder triggers re-indexing. |
| ADR-033 | Indexing is lazy and synchronous: it runs when memory is searched or its status is read, plus a manual rebuild (project managers). | No worker or broker to operate. Large projects will make the first search slow; move `ensure_indexed` to a background job when that matters. |
| ADR-034 | Only the current and approved version of each non-archived artifact is indexed. Search uses the approved version by default. | Agents ground on what people accepted, not on drafts. Callers may opt into current versions. |
| ADR-035 | Access filtering happens inside the query: organization, project, `artifact_id IN` the artifacts the caller may view, and the version rule. Hidden artifacts never reach ranking or the prompt. | Filtering after ranking can leak through counts, scores and prompt text. |
| ADR-036 | Vectors are 768-dimensional (`pgvector` on PostgreSQL, JSON with Python cosine on SQLite for tests). OpenAI requests `dimensions=768`; Ollama must use a 768-dimension model such as nomic-embed-text. | A fixed column keeps the schema simple. Changing dimension needs a migration and a full re-index. |
| ADR-037 | The default embedder is an offline hash of unigrams and bigrams. It is lexical, not semantic, and is rejected when `env=production`. | Runs everywhere with no key. Do not read its scores as semantic quality. |
| ADR-038 | Chunking is heading-aware (about 900 characters, 120 overlap); fenced code is not treated as headings. | Keeps a passage with its section title for citation. |
| ADR-039 | Document import extracts text (txt, md, pdf up to 200 pages, docx) and creates an ordinary draft artifact. The original file is not stored. Upload limit 5 MB. | Reuses permissions and approval. No file store exists yet. Scanned PDFs and images are not read (no OCR). |
| ADR-040 | Agent runs may add the top 5 approved memory passages to the prompt (`use_project_memory`, default on). Sources are recorded in `agent_runs.context_refs` and shown on the run page. A memory failure never fails the run. | Traceable grounding without making memory a point of failure. Passages are delimited as data like other inputs. |
| ADR-041 | Retrieval evaluation computes recall@k and MRR from questions with expected artifacts, stored in `rag_evaluations`, project managers only. | Retrieval quality is measured, not assumed. It needs real questions from the team. |
| ADR-042 | A fine-tuned model is served by any OpenAI-compatible endpoint and added through the `custom` provider (`AIFORGE_CUSTOM_LLM_BASE_URL`). | No serving code in the platform; Ollama, vLLM or a hosted endpoint all fit. |
| ADR-043 | `model_versions` records base model, license, training config, dataset card, metrics and artifact URI. A candidate or promoted version must have `eval_metrics`. Admin-only. | Prevents promoting an unevaluated model. Weights live outside Git. |
| ADR-044 | Training code lives in `model-training/` as a separate pure-Python package with its own tests. Training dependencies are not platform dependencies. | The platform runs without a GPU stack. |

## What was and was not verified
- Backend: 87 tests pass on SQLite and on PostgreSQL 16 with pgvector; ruff and mypy are clean.
- Pipeline: 7 tests cover validation, license check, scrubbing, de-duplication, splitting and metrics.
- OpenAI and Ollama embedders and the custom provider are tested with mocked HTTP only.
- No model has been trained or evaluated. There is no dataset, and `train_lora.py` has never run on a GPU.
- Retrieval quality on real embeddings and real project documents is unmeasured.
