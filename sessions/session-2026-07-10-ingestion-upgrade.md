# Session 2026-07-10 — Ingestion & Retrieval Upgrade

One-day arc: subject metadata → subject/book filtering → table-aware ingestion → re-index
endpoint → diff-detection embedding reuse → live stage progress. **All three books re-processed
onto the new pipeline and verified end-to-end with a real user query.** Backend suite: 320 tests
passing. Each row's detail doc has the full design and verified-behavior sections.

## What shipped

| Feature | Problem | Solution | Detail doc |
|---|---|---|---|
| Multi-book selection | Study queries always searched every book | `MetadataFilter.is_in` (OR-within-key, Chroma `$in` + BM25 predicate), `document_ids` threaded route→graph→FilterBuilder, "Search in" dropdown on Study page | [metadata-filtering.md](../docs/metadata-filtering.md) |
| Subject metadata | Chunks carried no subject; multi-subject Std 6–10 books unsupported | Filename-based book identification + deterministic divider-page detection (`rag/structuring/subject_rules.py`); every chunk guaranteed non-empty `subject` | [subject-metadata.md](../docs/subject-metadata.md) |
| Subject filtering | No way to scope retrieval by discipline | `GET /study/subjects` catalog (count-keyed cache) + Subject dropdown + `subjects` → `is_in={"subject": …}` merged with existing filters | [metadata-filtering.md](../docs/metadata-filtering.md), [study-agent.md](../docs/study-agent.md) |
| Table-aware ingestion | Tables garbled into paragraph chunks | Detect (PyMuPDF, cheap) → Docling (16-page windows, OCR off, per-window failure isolation) → Camelot fallback; dedicated `content_type="table"` chunks: markdown `text`, plain-text embed body; additive, never fails ingestion | [table-ingestion.md](../docs/table-ingestion.md) |
| Re-index endpoint + button | Pipeline improvements required delete + re-upload | `POST /documents/{id}/reindex` (admin): atomic Postgres swap, idempotent Chroma healing, per-document concurrency guard, cache invalidation; Re-index button on Knowledge Base page | [reindex.md](../docs/reindex.md) |
| Diff-detection reuse | Every re-index re-embedded everything | SHA-256 fingerprint of `embed_text` stamped per vector (`embed_text_hash` + `embedding_model`); re-index reuses matching stored vectors, embeds only misses | [reindex.md](../docs/reindex.md) |
| Live stage progress | Processing was a flat 50% black box | `IngestionProgressReporter` → `stage`/`detail`/real percent on the progress endpoint + UI ("embedding chunks — embedded 300/621 (120 reused)"); embedding batched via `asyncio.to_thread` so the loop can serve polls | [reindex.md](../docs/reindex.md), [knowledge-base-api.md](../docs/knowledge-base-api.md) |

## Corpus state at end of session (verified live)

| Book | Document id | Chunks | Tables | Fingerprinted | Subject |
|---|---|---|---|---|---|
| Class 12 Political Science | `93c068cf-…` | 621 | 35 | 621/621 | political science |
| Class 11 Political Science (fresh re-upload) | `2ca570a5-…` | 657 | 19 | 657/657 | political science |
| Indian Polity | `a175ea3a-…` | 2,063 | 422 | 2,063/2,063 | indian polity |
| **Total** | 3 docs | **3,341** | **476** | 100% | 100% non-empty |

## Operational lessons (cost us real time — don't repeat)

| Lesson | What happened |
|---|---|
| Don't edit backend files while a run is live | uvicorn `--reload` restarts the worker and orphans the document at `PROCESSING` (old data stays intact via the atomic swap, but the status needs a manual SQL reset before Re-index unblocks — happened twice) |
| Watch the venv | docling/camelot were first installed into global Python while the server ran on `venv/` — "not installed" at runtime despite a successful pip install |
| Docling memory is unbounded per conversion | 942-page book → `std::bad_alloc` → dead worker. Fixed: 16-page windows + per-window failure isolation. Capped retry peaked ~2.6 GB, completed ~41 min |
| Docling OCR default is waste on born-digital PDFs | `do_ocr=True` ran RapidOCR per candidate page, always empty. Disabled; `do_table_structure` stays on |

## Open items for next session

1. **Std 10 Social Science upload pending** — the first real multi-subject book. Filename must
   contain "social science" (e.g. `Class_10_Social_Science_English_Medium.pdf`). After ingestion:
   verify per-subject chunk counts and spot-check chunks from each discipline — divider detection
   has only been validated against synthetic fixtures ([subject-metadata.md](../docs/subject-metadata.md)
   known gaps).
2. **Intent-gated table boost** — noted design, deliberately not built: boost table chunks in
   reranking only for COMPARE/Tabulate-style intents, never a blanket `content_type=="table"`
   bonus. Two real data points so far where COMPARE questions answered fine from prose.
3. **Roadmap next** (from the module-map gap analysis): additional study modes (cheap — new
   intent rules + prompt templates), conversation memory (the big architectural gap), question
   types + descriptive answer evaluation for the Test Agent.
4. **Security before anything public**: `POST /auth/register` accepts caller-supplied `role`
   (anyone can self-register as admin — the reindex button/endpoint trusts that role); IDOR on
   plans/test results; `/study/query` unauthenticated.
