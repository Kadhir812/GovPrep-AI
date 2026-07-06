# Knowledge Base - Embedding Service

Converts chunks into OpenAI embedding vectors. The service batches requests, retries transient failures, supports in-memory caching, and embeds `Chunk.embed_text` rather than user-facing `Chunk.text`.

## Layers

| Layer | Path | Responsibility |
|---|---|---|
| Domain entity | `backend/domain/entities/embedding.py` | `Embedding` dataclass (`chunk_index`, `vector`, `model`) |
| Domain interface | `backend/domain/interfaces/embedding_service.py` | `IEmbeddingService` - `embed(chunks: list[Chunk]) -> list[Embedding]` |
| Contextual embedding | `backend/rag/embeddings/contextual_embedding.py` | `BookMetadata`, contextual `embed_text`, and flat filter-ready chunk metadata |
| Retry helper | `backend/rag/embeddings/retry.py` | `retry_with_backoff` - generic exponential-backoff retry, no new dependency |
| Service | `backend/rag/embeddings/openai_embedding_service.py` | `OpenAIEmbeddingService` - batches chunks, calls OpenAI, retries transient errors |
| Exceptions | `backend/core/exceptions/embedding.py` | `EmbeddingError` - raised when retries are exhausted |
| Config | `backend/core/config/settings.py` | `openai_api_key`, `embedding_model`, `embedding_batch_size`, `embedding_max_retries`, `embedding_retry_base_delay_seconds` |

Input is a `list[Chunk]` from [`rag/chunking`](document-chunking.md). Chunks can optionally be passed through `apply_contextual_embedding()` first so retrieval embeds richer book and section context while preserving the original text returned to users.

## Usage

```python
from rag.embeddings.contextual_embedding import BookMetadata, apply_contextual_embedding
from rag.embeddings.openai_embedding_service import OpenAIEmbeddingService

book = BookMetadata(
    board="Samacheer Kalvi",
    grade="12",
    subject="Political Science",
    medium="English",
)
chunks_for_embedding = apply_contextual_embedding(chunks, book)

service = OpenAIEmbeddingService(
    api_key=settings.openai_api_key,
    model=settings.embedding_model,              # default: "text-embedding-3-large"
    dimensions=1536,                             # default embedding dimensions
    batch_size=settings.embedding_batch_size,    # default: 100
    max_retries=settings.embedding_max_retries,  # default: 3
    retry_base_delay_seconds=settings.embedding_retry_base_delay_seconds,
    request_timeout=120.0,
    max_concurrent_requests=3,
    show_progress=True,
    cache_embeddings=True,
)

embeddings = service.embed(chunks_for_embedding)
```

For testing, an `OpenAI` client instance can be injected directly via the `client=` constructor parameter, bypassing the need for a real API key or network access. In that case `request_timeout` has no effect because the injected client owns its own configuration.

## Embedding a query

`embed_query(text: str) -> list[float]` embeds a single raw string directly, bypassing `Chunk`
entirely. This exists because `embed()` requires a `list[Chunk]` (reading `chunk.embed_text` per
item), which is the wrong shape for embedding an ad-hoc user search query — there's no book chunk
to wrap it in. It shares the same cache (keyed by `(model, dimensions, sha256(text))`, see
Caching below) and the same retry/backoff path as `embed()`, just without batching, since it's
always exactly one string. Used by [hybrid-retrieval.md](hybrid-retrieval.md) to embed the query
side of vector search.

## Contextual Embedding

`Chunk.text` remains the original chunk content. It is the text that should be shown to users and used for citations. `Chunk.embed_text` is the string sent to the embedding API.

`apply_contextual_embedding(chunks, book)` returns new immutable `Chunk` instances with `embed_text` populated like this:

```text
Samacheer Kalvi
Class 12
Political Science
English Medium
UNIT 1 ...
1.2 ...
Pages 4-5
--------------------------------------------------
The original chunk text...
```

The header includes book identity, unit, section, deepest heading when it adds new information, and page range. Heading labels are not duplicated when captured headings already include labels such as `UNIT 1`.

This improves retrieval quality for otherwise generic paragraphs because embeddings include the book and section context without polluting the text returned to the user.

## Chunk Metadata

`build_chunk_metadata(chunk, book)` produces flat metadata suitable for vector-store filters:

| Field | Notes |
|---|---|
| `board`, `class`, `subject`, `medium`, `edition` | Normalized lowercase underscore values where applicable |
| `unit`, `section` | Normalized structural labels, empty string if missing |
| `heading` | Original deepest heading text |
| `content_type` | `concept`, `exercise`, `glossary`, or `front_matter` |
| `page_start`, `page_end` | Physical page range |
| `token_count` | Estimated token count from chunking |

The embedding service itself returns only vectors. Persisting this metadata alongside vectors is a later vector-store integration step.

## Batching and Concurrency

Chunks are split into groups of `batch_size`, each sent as a single `embeddings.create(input=[...])` call. Batches run concurrently on a thread pool capped at `max_concurrent_requests` workers.

Each `Embedding.chunk_index` is mapped back from the response's `data[i].index` to the originating chunk's own `Chunk.index`, so final ordering always matches the input `chunks` list regardless of which batch finishes first.

## Dimensions

`OpenAIEmbeddingService` passes `dimensions=1024` by default to the OpenAI embeddings API. This keeps vector width explicit and stable for downstream storage. If dimensions are changed, the cache key changes too.

## Caching

When `cache_embeddings=True` (default), each chunk's vector is cached in-memory, keyed by `(model, dimensions, sha256(chunk.embed_text))`. A later `embed()` call on the same service instance skips the API call for any chunk whose embedding input, model, and dimensions already match.

The cache is per-instance and in-memory only. It does not persist across process restarts, and duplicate text within the same uncached batch is still sent together in that one API call.

## Progress Reporting

`show_progress=True` logs one line per completed batch (`"Embedded batch X/Y (N chunks)"`) via `logging.getLogger("rag.embeddings.openai_embedding_service")` at `INFO` level. Nothing prints to stdout directly; the caller must configure logging, such as `logging.basicConfig(level=logging.INFO)`, to see the output.

## Retry Behavior

Only transient errors are retried, via exponential backoff (`base_delay * 2^attempt`): `RateLimitError`, `APIConnectionError`, `APITimeoutError`, and `InternalServerError`. Non-transient errors such as authentication, permission, or bad-request failures propagate immediately.

The OpenAI client itself is constructed with `max_retries=0`, so the SDK's own hidden retry logic is disabled. `retry_with_backoff` is the single testable source of retry behavior.

If all `max_retries` attempts fail, the batch raises `EmbeddingError`.

## Known gaps / next steps

- Now called from [the ingestion pipeline](ingestion-pipeline.md), which builds one
  `OpenAIEmbeddingService` per ingestion run (see that doc's known gaps for why the in-memory
  cache below never actually gets reused across uploads).
- Retries are per-batch: a failure partway through a large chunk list does not resume from where it left off across `embed()` calls.
- No cost or rate-limit throttling beyond retry backoff and `max_concurrent_requests`.
- The in-memory cache has no eviction policy or size cap.
- Vector storage and metadata persistence are out of scope for this module (see
  [vector-storage.md](vector-storage.md) and [metadata-storage.md](metadata-storage.md)).
