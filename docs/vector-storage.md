# Knowledge Base — Vector Storage

Stores each chunk's embedding, display text, and filter-ready metadata in ChromaDB under one id.
Insert, update, and delete only — no querying/retrieval. Runs embedded (in-process), so no
separate Chroma server is required.

## Layers

| Layer | Path | Responsibility |
|---|---|---|
| Domain entity | `backend/domain/entities/vector_record.py` | `VectorRecord` — `id`, `embedding`, `text`, `metadata` bundled together |
| Domain interface | `backend/domain/interfaces/vector_store.py` | `IVectorStore` — `insert`, `update`, `delete` |
| Store | `backend/repositories/chroma/chroma_vector_store.py` | `ChromaVectorStore` — wraps a `chromadb.PersistentClient` collection |
| Exceptions | `backend/core/exceptions/vector_store.py` | `VectorStoreError` |
| Config | `backend/core/config/settings.py` | `chroma_persist_dir`, `chroma_collection_name` |

Input is a `list[VectorRecord]`, typically built from a `list[Chunk]` (see
[document-chunking.md](document-chunking.md)) paired with a `list[Embedding]` from
[embedding-service.md](embedding-service.md) — one `VectorRecord` per chunk, with
`record.text = chunk.text`, `record.embedding = embedding.vector`, and
`record.metadata = build_chunk_metadata(chunk, book)`.

## Usage

```python
from domain.entities.vector_record import VectorRecord
from repositories.chroma.chroma_vector_store import ChromaVectorStore

store = ChromaVectorStore(
    persist_dir=settings.chroma_persist_dir,        # default: "storage/chroma"
    collection_name=settings.chroma_collection_name, # default: "textbook_chunks"
)

records = [
    VectorRecord(id=str(chunk_uuid), embedding=embedding.vector, text=chunk.text, metadata=metadata)
    for chunk_uuid, chunk, embedding, metadata in ...
]

store.insert(records)
store.update(records)     # same shape, e.g. after re-embedding or re-chunking a document
store.delete([str(chunk_uuid) for chunk_uuid in ...])
```

For testing, a `chromadb.ClientAPI` instance can be injected directly via the `client=`
constructor parameter, bypassing disk persistence entirely (e.g. `chromadb.Client()`, Chroma's
in-memory/ephemeral client).

## Why one record instead of parallel lists

`insert`/`update` each take `list[VectorRecord]` rather than parallel `ids`/`embeddings`/`texts`/
`metadatas` lists. Bundling id, vector, text, and metadata into one dataclass per record makes it
impossible for the four lists to drift out of index alignment — a caller can't accidentally zip
embeddings from one chunk with metadata from another.

## Embedded mode

`ChromaVectorStore` calls `chromadb.PersistentClient(path=persist_dir)`, which runs Chroma
in-process and persists to a local directory — no server process, no network calls, matching how
file uploads already work (`storage/uploads/`, see [file-upload.md](file-upload.md)). The
directory is created automatically on first use. Client-side telemetry is disabled
(`anonymized_telemetry=False`) since there's no product analytics need for a local dev store.

If a standalone Chroma server is introduced later, only `ChromaVectorStore.__init__` needs to
change (e.g. to `chromadb.HttpClient`) — `IVectorStore` and every caller stay the same.

## Id choice

`VectorRecord.id` is caller-supplied and opaque to the store — nothing here generates or persists
ids. The intended id is the chunk's own primary key (`ChunkModel.id` from
`backend/db/models/knowledge_base/chunk.py`), stringified, so a chunk's vector can be looked up,
replaced, or removed by the same id used in Postgres. `EmbeddingMetadataModel.vector_id` is where
that id gets recorded once this store is wired into an indexing pipeline.

## Insert vs. update semantics

- `insert()` calls the underlying collection's `add()`. Chroma's `add()` silently skips (with a
  logged warning) any id that already exists — it does not raise, so calling `insert()` twice with
  the same id is not an error, but the second call is a no-op for that id. Use `update()` to
  actually change an existing record.
- `update()` calls the underlying collection's `update()`, which overwrites the embedding, text,
  and metadata for ids that already exist and is a no-op for ids that don't.
- Both accept an empty list as a no-op; neither method partially applies a batch — a Chroma-side
  failure raises `VectorStoreError` for the whole call.

## Metadata constraints

Chroma metadata values must be primitives (`str`, `int`, `float`, `bool`) — matching what
`build_chunk_metadata()` in [embedding-service.md](embedding-service.md#chunk-metadata) already
produces. `None` values and nested structures are not supported by Chroma and will raise.

## Configuration

Added to `backend/.env.example`:
```
CHROMA_PERSIST_DIR=storage/chroma
CHROMA_COLLECTION_NAME=textbook_chunks
```

## Dependencies

Added to `backend/requirements.txt`: `chromadb==0.5.23`. Also pins `posthog<4` — chromadb 0.5.23
calls posthog's old module-level `capture(distinct_id, event, properties)` signature for
(disabled) telemetry; posthog 4+ changed that signature, which otherwise fails on every Chroma
call (caught internally by chromadb and merely logged, but pinning avoids the noise and the
version mismatch entirely).

## Known gaps / next steps

- Now called from the upload flow via [the ingestion pipeline](ingestion-pipeline.md)
  (`DocumentIngestionPipeline`), which also records each vector's id/model/dimension into
  `EmbeddingMetadataModel` via `SqlAlchemyEmbeddingMetadataRepository`.
- No retrieval/query method on `IVectorStore`/`ChromaVectorStore` by design — this module only
  stores. Similarity search now exists as a separate read-side class, `ChromaVectorIndex`
  (`IVectorIndex`), used by [hybrid-retrieval.md](hybrid-retrieval.md) — kept apart from this
  module so a caller that only needs to search never depends on insert/update/delete.
- No batching inside `insert`/`update`/`delete` — a very large `list[VectorRecord]` is sent to
  Chroma in a single call.
