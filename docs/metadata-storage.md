# Knowledge Base — Metadata Storage

Persists documents and chunk metadata in PostgreSQL: document status/timestamps, and every
structural field a chunk carries (unit, section, heading, heading path, content type, page range,
token count). Vector storage is a separate module (see [vector-storage.md](vector-storage.md)) —
nothing here touches ChromaDB.

## Layers

| Layer | Path | Responsibility |
|---|---|---|
| Models | `backend/db/models/knowledge_base/{document,chunk}.py` | `DocumentModel` (`documents`), `ChunkModel` (`chunks`) |
| Domain | `backend/domain/entities/document.py`, `backend/domain/entities/chunk_record.py` | `Document`, `ChunkRecord` — persistence-agnostic dataclasses |
| Domain interfaces | `backend/domain/interfaces/{document_repository,chunk_repository}.py` | `IDocumentRepository`, `IChunkRepository` |
| Repository | `backend/repositories/postgres/{document_repository,chunk_repository}.py` | `SqlAlchemyDocumentRepository`, `SqlAlchemyChunkRepository` |
| Exceptions | `backend/core/exceptions/document.py` | `DocumentNotFoundError` |
| Migration | `backend/db/migrations/versions/9593ae9c3c2f_*.py` | Adds `documents.updated_at`; replaces `chunks.page`/`chunks.metadata_json` with typed structural columns |

`ChunkRecord` is distinct from the `Chunk` dataclass used by [chunking](document-chunking.md) and
[embeddings](embedding-service.md): `Chunk` is an ephemeral pipeline value (0-based `index`, no
identity), while `ChunkRecord` is what comes back from the database (`id`, `document_id`,
`created_at`). `SqlAlchemyChunkRepository.create_many` is the conversion point between the two.

## Usage

```python
from repositories.postgres.chunk_repository import SqlAlchemyChunkRepository
from repositories.postgres.document_repository import SqlAlchemyDocumentRepository

document_repo = SqlAlchemyDocumentRepository(session)
chunk_repo = SqlAlchemyChunkRepository(session)

document = await document_repo.create(
    title="Class 11 Political Science", filename="book.pdf", file_type="pdf",
    source=DocumentSource.UPLOAD, hash_=content_hash,
)

await document_repo.update_status(document.id, DocumentStatus.PROCESSING)

chunk_records = await chunk_repo.create_many(document.id, chunks)  # chunks: list[Chunk]

await document_repo.update_status(document.id, DocumentStatus.COMPLETED)
```

`session` is the request-scoped `AsyncSession` from `db/session/get_db` — same commit/rollback
lifecycle as every other Postgres repository (commit happens once the caller's unit of work
finishes; an exception rolls everything in that session back, including any chunk rows already
added but not yet flushed to a committed transaction).

## Document status and timestamps

`IDocumentRepository.update_status(document_id, status)` is the only way `DocumentStatus`
(`pending → processing → completed/failed`) changes after creation. It raises
`DocumentNotFoundError` if the id doesn't exist. `DocumentModel.updated_at` has
`onupdate=func.now()`, so every status change (or any future column update through this row)
bumps it automatically — no repository code sets it by hand. `uploaded_at` remains the creation
timestamp and never changes after `create()`.

## Chunk metadata columns

`ChunkModel` mirrors every field on the `Chunk` domain entity used by chunking, so nothing is
lost when a chunk is persisted:

| Column | Type | Source |
|---|---|---|
| `unit`, `section`, `heading` | nullable `String` | `Chunk.unit` / `.section` / `.heading` |
| `heading_path` | `JSONB` array, not null | `Chunk.heading_path` (tuple round-trips through a list) |
| `content_type` | `String`, not null | `Chunk.content_type` |
| `page_start`, `page_end` | `Integer`, not null | `Chunk.page_start` / `.page_end` |
| `token_count` | `Integer`, not null | `Chunk.token_count` |
| `created_at` | `DateTime`, server default `now()` | set once, on insert |

`(document_id, chunk_index)` has a unique constraint (`uq_chunks_document_id_chunk_index`), since
`Chunk.index` is defined as sequential and unique within one document
(see [document-chunking.md](document-chunking.md)). Re-chunking a document must go through
`delete_by_document_id()` first — `create_many()` does not upsert, so re-inserting the same
`chunk_index` for a document raises a Postgres `IntegrityError`.

## Superseded columns

The original `chunks` table (from the first migration) had a single nullable `page` column and a
catch-all nullable `metadata_json` blob. Both were unused by any code path — nothing had been
built yet to populate them — so the new migration drops them in favor of explicit `page_start`/
`page_end` and the typed columns above, matching how every other table in this schema (e.g.
`documents`) uses flat typed columns rather than a JSON catch-all.

## Known gaps / next steps

- Now called from the upload flow via [the ingestion pipeline](ingestion-pipeline.md)
  (`DocumentIngestionPipeline`), which transitions a document's status through
  `pending → processing → completed/failed` and calls `create_many` after chunking.
  `EmbeddingMetadataModel` also now has a repository (`SqlAlchemyEmbeddingMetadataRepository`),
  used by that same pipeline to link each chunk to its Chroma vector id.
- No `update` method for an individual chunk — reprocessing is delete-then-recreate, not per-row
  update, since chunk boundaries can shift entirely when a document is re-chunked. Nothing calls
  `delete_by_document_id` yet either — there's no re-ingestion trigger, only the initial one from
  upload.
