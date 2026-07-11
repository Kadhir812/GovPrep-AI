# Knowledge Base — Re-Index Endpoint

`POST /api/v1/documents/{id}/reindex` (admin-only, `202 Accepted`) reprocesses an
already-uploaded book through the **latest** ingestion pipeline — chunking, subject metadata,
table extraction, contextual embeddings, Chroma metadata — without delete + re-upload. The
document's identity (id, filename, hash, `uploaded_at`) and upload history are untouched; only
derived data is rebuilt. This is how existing books pick up pipeline improvements (e.g. subject
metadata and table chunks shipped after they were ingested).

## Pieces

| Piece | Path | Responsibility |
|---|---|---|
| Route | `api/v1/routes/documents.py` | `require_role(ADMIN)`; 404 unknown, 409 while mid-(re)ingestion; schedules the background task |
| Replace mode | `services/knowledge_base/ingestion_pipeline.py` — `run(document, replace_existing=True)` | the swap + heal logic (below); `replace_existing=False` is byte-for-byte the old upload path |
| Vector listing | `IVectorStore.list_ids(document_id)` (new), `ChromaVectorStore` | find one document's vectors without touching any other's |
| Concurrency guard | `services/knowledge_base/reindex_guard.py` | in-process per-document reservation; route acquires before scheduling, task releases in `finally` |
| Background task | `api/v1/dependencies/documents.py` — `run_reindex_pipeline` | own DB session (request session is closed by then), cache invalidation, guard release |
| Cache invalidation | `invalidate_cached_bm25_index()`, `invalidate_cached_subjects()` (new public helpers) | the BM25/subject caches are chunk-**count**-keyed; a re-index can change content without changing count, so the task invalidates explicitly |

## Atomicity / resumability model

Order of operations in a replace run, and what each interruption point means:

1. **Heal** — Chroma vectors of this document whose ids no longer exist in the `chunks` table
   (leftovers of a previously interrupted run) are deleted. Idempotent: re-running a re-index
   always converges.
2. **Build everything new** — parse, chunk (+ tables), embed. Nothing existing has been touched;
   any failure here leaves the old data fully searchable (status → `failed`, old chunks/vectors
   intact).
3. **Insert new vectors** into Chroma under new ids (old ones still present — retrieval briefly
   sees old + new side by side, never a document with nothing).
4. **One Postgres transaction**: delete old chunk rows (cascades `embeddings_metadata` via FK),
   insert new rows, mark `completed`, commit — the atomic pivot. An exception before the commit
   rolls back and compensates by deleting the *new* vectors; the old state survives untouched.
5. **After the commit**: best-effort delete of the old vectors. A crash here leaves orphans that
   step 1 removes on the next run.

There is no true cross-store transaction (Postgres + embedded Chroma), so the guarantee is:
**Postgres is always consistent** (single-transaction swap), and **Chroma converges** (heal step
+ post-commit cleanup) — an interrupted run is retried, never manually repaired.

## Diff detection — embedding reuse

A re-index does **not** re-embed chunks whose embedding input is unchanged. The diff key is a
SHA-256 fingerprint of `chunk.embed_text` — the exact string the embedding services send to the
model — stamped into every vector's Chroma metadata at write time (`embed_text_hash`, plus
`embedding_model` for provenance).

| Piece | Path | Responsibility |
|---|---|---|
| Fingerprint + plan | `services/knowledge_base/embedding_reuse.py` | `embed_text_fingerprint()`, `plan_embedding_reuse(chunks, stored)` — pure, positional plan: which chunks reuse which stored vector, which must be embedded |
| Stored-vector fetch | `IVectorStore.get_stored_embeddings(document_id)` (new), entity `StoredEmbedding` | one document's vectors + fingerprints + models |
| Pipeline hook | `DocumentIngestionPipeline._embed_with_reuse()` | replace runs embed only the plan's misses; fresh ingestions are unchanged |

Semantics fall out of the fingerprint choice:

- **Parser / chunker / contextual-header changes** that alter the embedding input → different
  fingerprint → re-embedded (correct: the old vector no longer represents the text).
- **Subject-metadata, Chroma-metadata, or table-extraction changes** that don't touch an existing
  chunk's embed text → identical fingerprint → stored vector reused, zero API cost for that
  chunk. New table chunks are embedded; unchanged text chunks around them are not.
- Duplicate fingerprints are consumed one-for-one (a stored vector is never handed out twice);
  stored vectors are fetched *before* the heal step, so embeddings paid for by an interrupted
  run remain reusable when it's retried.
- **Vectors written before fingerprinting existed have no hash and never match** — the first
  re-index of an old book pays full embedding price and writes fingerprints; every re-index
  after that only embeds what actually changed.

The reuse still flows through the normal swap (new record ids, old set deleted post-commit) —
it saves embedding calls, never consistency guarantees. Reused/embedded counts are logged per
run.

## Progress & concurrency

- Progress: the run reuses the upload lifecycle (`processing → completed/failed`), and the
  pipeline publishes **live stage-level progress** into a process-local registry
  (`services/knowledge_base/ingestion_progress.py`): `GET /documents/{id}/progress` returns
  `stage` ("parsing pages", "extracting tables", "embedding chunks", "swapping database rows",
  ...), `detail` ("embedded 300/621 (120 reused, no API cost)"), and a stage-waypoint
  `progress_percent` instead of the old flat 50%. The Knowledge Base page shows stage + detail
  under the progress bar; every update is also logged to the server console. Embedding — the
  dominant stage — goes out in 100-chunk slices via `asyncio.to_thread`, both to publish live
  counts and to keep the event loop free to answer those polls (one monolithic synchronous embed
  call used to block the loop for the whole stage). A terminal status always wins over any
  leftover snapshot, and the snapshot is cleared in a `finally`.
- Concurrency: 409 if the document's status is `pending`/`processing`, and an in-process
  per-document reservation (`reindex_guard`) closes the race between two quick requests. The
  guard is process-local by design — embedded Chroma already implies a single API process.

## Verified behavior

16 unit tests (`test_reindex_pipeline.py` + `test_embedding_reuse.py`), all against fakes
recording a shared event log so *ordering* is asserted directly: the Postgres swap happens
delete-old → create-new → commit with old-vector deletion strictly after the commit; a failure
before any write leaves old data fully intact; a Postgres failure after the new-vector insert
rolls back, compensates the new vectors, and keeps the old ones; orphans from a simulated crash
are healed before any new writes; a plain (non-replace) ingestion run never touches the delete
machinery; document identity writes are limited to status + extracted metadata; the guard blocks
a concurrent re-index of the same document and is per-document. Diff detection: an unchanged
chunk re-indexes with **zero** embedding calls and carries its stored vector + model forward;
changed embed text and legacy no-fingerprint vectors are always re-embedded; duplicate
fingerprints consume stored vectors one-for-one; fresh ingestions stamp fingerprints without
fetching stored vectors. Route registration + admin guard verified against the live app object.
Full suite: 307 tests passing.

## Known gaps

- The reindex response is the document snapshot at acceptance time (202); completion is observed
  via the progress endpoint — no webhook/notification.
- No frontend button yet — call it via the API (`KnowledgeBasePage` is the natural home for a
  "Re-index" action).
- The guard does not survive a process restart mid-run (the run itself is interrupt-safe; a
  restarted process simply allows a new run, whose heal step cleans up).
- Embedding reuse only starts paying off from the *second* re-index of any book indexed before
  fingerprinting existed (the first one writes the fingerprints). Chunks whose text is identical
  but whose contextual header shifted (e.g. a heading-detection fix renames their unit) are
  re-embedded even though a human might call them "unchanged" — the fingerprint is deliberately
  exact rather than clever.
