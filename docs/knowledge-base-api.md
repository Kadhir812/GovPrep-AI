# Knowledge Base API

The document-management surface of the knowledge base: upload, list, inspect status/progress, and
delete. No retrieval/search endpoints — finding a chunk's content by meaning is a separate,
not-yet-built stage (see [ingestion-pipeline.md](ingestion-pipeline.md#known-gaps--next-steps)).

## Layers

| Layer | Path | Responsibility |
|---|---|---|
| Service | `backend/services/knowledge_base/document_service.py` | `DocumentService` — list, get, progress, delete |
| Schemas | `backend/api/v1/schemas/documents.py` | `DocumentResponse`, `DocumentListResponse`, `DocumentProgressResponse` |
| Dependencies | `backend/api/v1/dependencies/documents.py` | `get_document_service` |
| Routes | `backend/api/v1/routes/documents.py` | All endpoints below |
| Domain entity | `backend/domain/entities/document_progress.py` | `DocumentProgress` |

`DocumentService` is separate from `UploadService` (upload, see [file-upload.md](file-upload.md))
and `DocumentIngestionPipeline` (processing, see [ingestion-pipeline.md](ingestion-pipeline.md)) —
this service only reads and removes documents those two already produced. It depends on
`IDocumentRepository`, `IChunkRepository`, `IVectorStore`, and `IUnitOfWork` — all interfaces
already introduced by earlier stages, so no new storage abstractions were needed here.

## Endpoints

All under `/api/v1/documents`, all requiring a Bearer access token:

| Method | Path | Auth | Description |
|---|---|---|---|
| POST | `/upload` | any authenticated role | Upload a file; schedules ingestion in the background (see [file-upload.md](file-upload.md)) |
| GET | `` | any authenticated role | List documents, paginated |
| GET | `/{document_id}` | any authenticated role | One document, including its current `status` |
| GET | `/{document_id}/progress` | any authenticated role | Ingestion progress for one document |
| DELETE | `/{document_id}` | **admin only** | Delete a document and everything derived from it |

There is no per-document ownership in this schema (`documents` has no `uploaded_by` column) — the
knowledge base is shared, so list/status/progress are readable by any authenticated role. Delete
is destructive and shared, so it's gated with the existing `require_role(Role.ADMIN)` dependency
(see [authentication.md](authentication.md#role-based-access-control)).

### List documents

`GET /api/v1/documents?limit=20&offset=0` (`limit` 1–100, default 20; `offset` ≥ 0, default 0).
Returns:
```json
{"items": [ ...DocumentResponse... ], "total": 42, "limit": 20, "offset": 0}
```
Ordered newest-first (`uploaded_at DESC`). `total` is a separate `COUNT(*)` query, not the length
of `items`, so a client can page through results correctly.

### Document status

`GET /api/v1/documents/{document_id}` returns the full `DocumentResponse` — `status` is just one
field on it (`pending`/`processing`/`completed`/`failed`), alongside `language` and `total_pages`
(populated by the ingestion pipeline's extract-metadata step) and both timestamps. `404` if the id
doesn't exist.

### Processing progress

`GET /api/v1/documents/{document_id}/progress` returns:
```json
{"document_id": "...", "status": "processing", "progress_percent": 50, "chunk_count": 0}
```
`progress_percent` is a fixed mapping from `status`, not a live step counter:

| Status | progress_percent |
|---|---:|
| `pending` | 0 |
| `processing` | 50 |
| `completed` | 100 |
| `failed` | 100 (the attempt is finished, not that it succeeded) |

`chunk_count` is the number of chunk rows currently persisted for the document (via
`IChunkRepository.get_by_document_id`) — it stays `0` through `pending` and `processing`, since
`DocumentIngestionPipeline` only writes chunk rows once, near the end of a successful run (see
[ingestion-pipeline.md](ingestion-pipeline.md#chunk-and-vector-ids-are-generated-up-front)), not
incrementally per chunk. A more granular percentage (e.g. per pipeline step) would require the
pipeline itself to persist step-level checkpoints, which it doesn't do today — this endpoint
reports the truth of what's currently knowable, not a fabricated finer-grained number.

### Delete document

`DELETE /api/v1/documents/{document_id}` → `204 No Content`. Deletes, in order:

1. The `documents` row, which cascades to `chunks` and `embeddings_metadata` in the same
   Postgres transaction (`ON DELETE CASCADE`, see
   [metadata-storage.md](metadata-storage.md#chunk-metadata-columns)) — committed immediately via
   `IUnitOfWork`, the same abstraction the ingestion pipeline uses.
2. The chunk's vectors in Chroma, by id, best-effort (`IVectorStore.delete`, swallowing
   `VectorStoreError`) — read *before* step 1 so the ids are still known, but only deleted *after*
   step 1 commits.
3. The original uploaded file on disk (`{UPLOAD_DIR}/{document_id}{extension}`), via
   `Path.unlink(missing_ok=True)`.

The Postgres delete is deliberately committed before touching Chroma or disk: if step 2 or 3 fails
partway, the worst case is a harmless orphaned vector or an orphaned file — never a dangling
relational row pointing at data that no longer exists. `404` if the document doesn't exist;
deleting an already-deleted id is idempotently `404`, not a silent no-op `204`.

## Re-index (added later)

`POST /documents/{id}/reindex` (admin-only, 202) reprocesses an existing book through the latest
ingestion pipeline in place — same document id and upload history, freshly rebuilt
chunks/subject metadata/table chunks/embeddings/Chroma metadata, atomic Postgres swap with
idempotent Chroma healing, progress via the existing progress endpoint. Full detail:
[reindex.md](reindex.md).

## Known gaps / next steps

- No retrieval endpoints, by design — nothing here returns chunk content or similarity results.
- No `GET` filter by `status`/`source`/`file_type` — listing is unfiltered pagination only.
- Delete has no soft-delete/undo — it's immediate and irreversible from the API's perspective
  (the file and vectors are gone; only Postgres's own crash-durability protects the transaction
  itself).
- ~~`progress_percent` is coarse (four fixed values)~~ — while a run is live, the progress
  endpoint now returns stage-level `stage`/`detail`/`progress_percent` published by the pipeline
  itself ("embedding chunks — embedded 300/621", see [reindex.md](reindex.md)); the four fixed
  values remain only as the fallback when no run is active.
