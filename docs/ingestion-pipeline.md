# Knowledge Base — Ingestion Pipeline

Wires every previously-standalone RAG stage into one workflow that runs automatically after
upload: parse → extract metadata → chunk → generate embeddings → store vectors → store metadata →
mark completed. This is the integration point every earlier stage's docs called a "known gap." No
retrieval/query logic lives here.

## Workflow

```
Upload (already persisted + written to disk)
  -> Parse                          (IDocumentParser)
  -> Extract metadata               (IDocumentMetadataExtractor) -> persisted onto the Document row
  -> Chunk                          (IChunker)
  -> Generate embeddings            (IEmbeddingService)
  -> Store vectors                  (IVectorStore)
  -> Store metadata                 (IChunkRepository + IEmbeddingMetadataRepository)
  -> Mark document completed        (IDocumentRepository.update_status)
```

## Layers

| Layer | Path | Responsibility |
|---|---|---|
| Pipeline | `backend/services/knowledge_base/ingestion_pipeline.py` | `DocumentIngestionPipeline` — orchestrates the workflow above |
| DI wiring | `backend/api/v1/dependencies/documents.py` | `build_ingestion_pipeline`, `run_ingestion_pipeline` |
| Route | `backend/api/v1/routes/documents.py` | `POST /api/v1/documents/upload` schedules ingestion via `BackgroundTasks` |
| New domain interfaces | `backend/domain/interfaces/{document_parser,document_metadata_extractor,unit_of_work,embedding_metadata_repository}.py` | Facade-level Parse/Extract-metadata steps, transaction boundary, embedding-bridge repository |
| New domain entities | `backend/domain/entities/{chunk_record,embedding_metadata}.py` | Persisted chunk record; `EmbeddingMetadata`/`EmbeddingMetadataInput` |
| New repository | `backend/repositories/postgres/{embedding_metadata_repository,unit_of_work}.py` | `SqlAlchemyEmbeddingMetadataRepository`, `SqlAlchemyUnitOfWork` |

## Every step is replaceable

`DocumentIngestionPipeline.__init__` takes nine constructor-injected collaborators, each typed to
an interface, never a concrete class:

| Step | Interface | Current implementation |
|---|---|---|
| Parse | `IDocumentParser` | `rag.parsing.document_parser.DocumentParser` |
| Extract metadata | `IDocumentMetadataExtractor` | `rag.metadata.metadata_extractor.MetadataExtractor` |
| Chunk | `IChunker` | `rag.chunking.recursive_chunker.RecursiveChunker` |
| Generate embeddings | `IEmbeddingService` | `rag.embeddings.openai_embedding_service.OpenAIEmbeddingService` |
| Store vectors | `IVectorStore` | `repositories.chroma.chroma_vector_store.ChromaVectorStore` |
| Store chunk metadata | `IChunkRepository` | `repositories.postgres.chunk_repository.SqlAlchemyChunkRepository` |
| Store embedding metadata | `IEmbeddingMetadataRepository` | `repositories.postgres.embedding_metadata_repository.SqlAlchemyEmbeddingMetadataRepository` |
| Mark completed / status | `IDocumentRepository` | `repositories.postgres.document_repository.SqlAlchemyDocumentRepository` |
| Transaction boundary | `IUnitOfWork` | `repositories.postgres.unit_of_work.SqlAlchemyUnitOfWork` |

`DocumentIngestionPipeline` itself imports none of the concrete classes above and no SQLAlchemy —
it only imports `domain.interfaces.*`. All wiring of concrete implementations happens in one
place, `build_ingestion_pipeline()`, so swapping a step (e.g. a different embedding model, a
Chroma server instead of embedded mode, a different chunker) means changing one function, not the
pipeline. This was verified directly: the pipeline was run end-to-end against a fake
`IEmbeddingService` (no OpenAI calls) to confirm the orchestration logic works with a completely
different embedding implementation plugged in.

### Why `IDocumentParser` / `IDocumentMetadataExtractor` are new interfaces

`IFileParser` and `IMetadataExtractor` already existed, but only for the *per-format* parsers/
extractors (`parse(content, filename)` — no `file_type`). The facades that dispatch by file type
(`DocumentParser`, `MetadataExtractor`, see [document-parsing.md](document-parsing.md) and
[metadata-extraction.md](metadata-extraction.md)) had no interface of their own and weren't
declared to implement one. Since the pipeline operates at the facade level (it doesn't know or
care whether a document is a PDF/TXT/Markdown), it needed its own interfaces at that level.
`DocumentParser` and `MetadataExtractor` now explicitly implement `IDocumentParser` /
`IDocumentMetadataExtractor` — a one-line change to each, since their method signatures already
matched.

### Why `IUnitOfWork`

Every other service in this codebase (e.g. `UploadService`) runs inside a FastAPI request, using
the session `Depends(get_db)` hands it — that dependency commits on success and rolls back on
exception once the route returns (see [authentication.md](authentication.md)). The ingestion
pipeline instead runs as a `BackgroundTasks` job *after* the response is already sent, so the
request's session no longer exists by the time it runs (`run_ingestion_pipeline` opens a fresh
`AsyncSessionLocal()` for it). Nobody else commits on the pipeline's behalf, so the pipeline has
to own that boundary itself — but per the documented rule that services never import SQLAlchemy
directly, it depends on `IUnitOfWork.commit()`/`.rollback()` rather than an `AsyncSession`.

## Chunk and vector ids are generated up front

`run()` generates one `uuid.uuid4()` per chunk *before* embedding or storing anything
(`chunk_ids = [uuid.uuid4() for _ in chunks]`). That id is used as both the Chroma `VectorRecord.id`
and the chunk's own Postgres primary key (`IChunkRepository.create_many(..., ids=chunk_ids)`),
so a chunk's vector and its relational row always share one id — no separate id-lookup step is
needed to connect them. `IEmbeddingMetadataRepository` then records, per chunk, which
`vector_id`/`collection_name`/`embedding_model`/`embedding_dimension` its embedding used.

## Status lifecycle and failure handling

`run()` sets `PROCESSING` immediately (committed on its own, so the status is visible right away
even if the rest of the pipeline takes minutes), then runs parse through store-metadata inside a
single try block:

- **On success**: `COMPLETED` is set and everything (extracted metadata, chunk rows, embedding
  metadata rows, completed status) commits together in one transaction.
- **On failure**: the session is rolled back (undoing any partially-flushed chunk/embedding-
  metadata rows — those two repositories share the pipeline's one session, so that side is fully
  atomic), then `FAILED` is set and committed in a fresh statement, and the original exception is
  re-raised.
- **Compensating vector cleanup**: Chroma is a separate store from Postgres, so a Postgres-side
  failure *after* vectors were already inserted can't be undone by a SQL rollback. If any vectors
  were inserted before the failure, `run()` best-effort deletes them by id (using
  `IVectorStore.delete`, swallowing `VectorStoreError` so a cleanup failure doesn't mask the
  original error) before marking the document `FAILED`. This was verified directly: forcing a
  Postgres-side failure after a successful vector insert leaves zero orphaned vectors in Chroma.

`run_ingestion_pipeline` (the `BackgroundTasks` entrypoint) additionally catches and logs any
exception `run()` re-raises, since nothing else observes a background task's exception — by the
time it would propagate, the HTTP response was already sent.

## Wiring into upload

`POST /api/v1/documents/upload` (see [file-upload.md](file-upload.md)) now calls
`background_tasks.add_task(run_ingestion_pipeline, document, settings)` right before returning its
`201` response. The upload response time is unaffected — parsing, chunking, embedding, and storage
all happen after the client already has its `document.id` and `status: "pending"`. `UploadService`
itself is unchanged and still has no knowledge of ingestion, FastAPI's `BackgroundTasks`, or
anything downstream — the wiring lives entirely in the route.

## Known gaps / next steps

- No contextual embedding: `Chunk.embed_text` stays equal to `Chunk.text` throughout the
  pipeline. `apply_contextual_embedding()` (see
  [embedding-service.md](embedding-service.md#contextual-embedding)) needs a `BookMetadata`
  (board/class/subject/medium) that nothing currently supplies at upload time — the upload
  endpoint only accepts a file. Wiring that in requires extending the upload request contract,
  which is out of scope here.
- Vector metadata stored in Chroma is structural only (`document_id`, `unit`, `section`,
  `heading`, `content_type`, `page_start`, `page_end`, `token_count`) — no book-level fields,
  for the same reason.
- No retry/resume: a mid-pipeline failure marks the document `FAILED` but nothing automatically
  retries it. Re-ingesting the same document isn't exposed by any endpoint yet, and
  `IChunkRepository.create_many` would reject a second run's chunk rows outright (unique
  constraint on `(document_id, chunk_index)`, see
  [metadata-storage.md](metadata-storage.md#chunk-metadata-columns)) unless the caller
  `delete_by_document_id` first.
- No progress reporting beyond the `status` column — a client polling `GET`-by-id would only ever
  see `pending` → `processing` → `completed`/`failed`, not per-step progress. There's also no
  `GET` endpoint for a document yet, so today a client has no way to observe status changes at
  all after the initial `201`.
- Each ingestion run builds its own `OpenAIEmbeddingService` and `ChromaVectorStore` instance
  (see `build_ingestion_pipeline`) rather than reusing an app-lifetime singleton — consistent with
  how every other service in this codebase is constructed per-request, but means the embedding
  cache (see [embedding-service.md](embedding-service.md#caching)) never persists across uploads.
