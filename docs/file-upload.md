# Knowledge Base — File Upload

Accepts PDF, TXT, and Markdown files, validates them, deduplicates by content hash, and stores the original file — no parsing, chunking, or embedding.

## Layers

| Layer | Path | Responsibility |
|---|---|---|
| Model | `backend/db/models/knowledge_base/document.py` | `DocumentModel` (`documents` table) |
| Domain | `backend/domain/entities/document.py` | `Document` dataclass, `DocumentStatus` (`pending/processing/completed/failed`), `DocumentSource` (`upload/notion/google_drive/web/current_affairs`) enums |
| Domain interface | `backend/domain/interfaces/document_repository.py` | `IDocumentRepository` — `get_by_hash`, `create` |
| Repository | `backend/repositories/postgres/document_repository.py` | `SqlAlchemyDocumentRepository` |
| Service | `backend/services/knowledge_base/upload_service.py` | `UploadService` — validation, hashing, dedup, disk write |
| Schema | `backend/api/v1/schemas/documents.py` | `DocumentResponse` |
| Dependencies | `backend/api/v1/dependencies/documents.py` | DI wiring (`get_upload_service`) |
| Route | `backend/api/v1/routes/documents.py` | `POST /api/v1/documents/upload` |
| Exceptions | `backend/core/exceptions/upload.py` | `UnsupportedFileTypeError`, `FileTooLargeError`, `DuplicateDocumentError` |

## Endpoint

`POST /api/v1/documents/upload` — multipart form, field name `file`. Requires a valid access token (`Authorization: Bearer ...`); any authenticated role (student or admin) may upload.

Response `201`:
```json
{
  "id": "uuid",
  "title": "sample",
  "filename": "sample.pdf",
  "file_type": "pdf",
  "source": "upload",
  "status": "pending",
  "hash": "sha256 hex digest",
  "uploaded_at": "2026-07-04T06:16:54Z"
}
```

## Validation flow (`UploadService.upload`)

1. **File type** — checked by extension (`.pdf`, `.txt`, `.md`), not by declared `content_type` (browsers/clients are inconsistent about MIME types for `.md`/`.txt`). Anything else → `415 Unsupported Media Type`.
2. **Size** — reads at most `MAX_UPLOAD_SIZE_MB + 1` bytes from the upload stream. If that many bytes come back, the file is over the limit and is rejected (`413 Request Entity Too Large`) without ever buffering an arbitrarily large payload into memory.
3. **Hash** — SHA256 over the full content, stored in `documents.hash` (unique-indexed).
4. **Duplicate check** — `get_by_hash` against the repository; a match returns `409 Conflict` with the existing document's id in the response body, so the caller can look up what's already there instead of re-uploading.
5. **DB record** — created first via the repository (status `pending`, source `upload`, title = filename without extension) so the generated id is available for the filename on disk.
6. **Disk write** — original bytes saved to `{UPLOAD_DIR}/{document_id}{extension}` (default `storage/uploads/`), off the event loop via `asyncio.to_thread`.

### Why DB record before disk write

The request's DB session (`get_db` in `db/session/__init__.py`) commits only after the endpoint returns successfully, and rolls back on any exception. So if the disk write fails after the DB insert, the exception propagates out of the route and the DB insert is rolled back automatically — no orphaned `documents` row, no extra cleanup code needed.

## Configuration

Added to `backend/.env.example`:
```
UPLOAD_DIR=storage/uploads
MAX_UPLOAD_SIZE_MB=25
```

## Known gaps / next steps

- `status` now transitions automatically after upload: `upload_document` schedules
  [the ingestion pipeline](ingestion-pipeline.md) as a `BackgroundTasks` job right before
  returning its `201`, which moves the document through
  `pending → processing → completed`/`failed`. The upload response itself still only ever
  reports `pending`, since ingestion runs after the response is sent.
- List, fetch, and delete are now covered by [knowledge-base-api.md](knowledge-base-api.md) — a
  client can poll `GET /api/v1/documents/{id}` or `.../progress` to observe the status change
  after the initial `201` response.
- No storage quota or per-user upload limits.
