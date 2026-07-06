# Knowledge Base — Hybrid Retrieval

Combines ChromaDB vector search and BM25 keyword search into one ranked, deduplicated result list.
No reranking model and no LLM call happen anywhere in this module — fusion is pure arithmetic
(Reciprocal Rank Fusion) over two independently-ranked candidate lists.

## Layers

| Layer | Path | Responsibility |
|---|---|---|
| Domain entities | `backend/domain/entities/{indexed_chunk,scored_chunk}.py` | `IndexedChunk` (id, text, metadata), `ScoredChunk` (+ `score`) |
| Domain interfaces | `backend/domain/interfaces/{vector_index,keyword_index}.py` | `IVectorIndex`, `IKeywordIndex` |
| Vector search | `backend/rag/retrieval/vector_index.py` | `ChromaVectorIndex` — read side of the embedded Chroma store |
| Keyword search | `backend/rag/retrieval/bm25_index.py` | `BM25Index` — `rank_bm25.BM25Okapi` over an in-memory corpus |
| Fusion | `backend/rag/retrieval/hybrid_retriever.py` | `HybridRetriever` — RRF merge, dedup, top-k |

Input is a `ProcessedQuery` from [query-processing.md](query-processing.md) plus a
pre-computed query embedding (via `IEmbeddingService.embed_query`, see
[embedding-service.md](embedding-service.md#embedding-a-query)). Output is `list[ScoredChunk]`,
each exactly `{chunk_id, text, metadata, score}`.

## Usage

```python
from rag.embeddings.openai_embedding_service import OpenAIEmbeddingService
from rag.query_processing.query_processor import QueryProcessor
from rag.retrieval.bm25_index import BM25Index
from rag.retrieval.hybrid_retriever import HybridRetriever
from rag.retrieval.vector_index import ChromaVectorIndex

vector_index = ChromaVectorIndex(persist_dir=settings.chroma_persist_dir, collection_name=settings.chroma_collection_name)
keyword_index = BM25Index(corpus=vector_index.get_all())  # snapshot of everything currently indexed
retriever = HybridRetriever(vector_index=vector_index, keyword_index=keyword_index)

embedder = OpenAIEmbeddingService(api_key=settings.openai_api_key)
processed_query = QueryProcessor().process("What is FR?")
query_embedding = embedder.embed_query(processed_query.normalized_query)

results = retriever.retrieve(processed_query, query_embedding, top_k=5)
for r in results:
    r.chunk_id  # Chroma vector id (== the chunk's Postgres id, see metadata-storage.md)
    r.text      # original chunk text
    r.metadata  # flat structural metadata, whatever was stored alongside the vector
    r.score     # fused RRF score - see "Why RRF" below, not a similarity percentage
```

`BM25Index` takes its corpus as a plain constructor argument rather than reading anything itself,
so `vector_index.get_all()` is one valid source but not the only one — any `list[IndexedChunk]`
works.

## Why the keyword index's corpus comes from Chroma, not Postgres

`ChunkRecord` (Postgres, see [metadata-storage.md](metadata-storage.md)) and the vector stored in
Chroma both exist per chunk, but only Chroma is guaranteed to hold exactly the set of chunks that
successfully finished ingestion — `DocumentIngestionPipeline` writes vectors and chunk rows in the
same step, but the whole point of hybrid search is that both retrieval methods search the *same*
corpus. Building the BM25 corpus from `IVectorIndex.get_all()` (Chroma) rather than a separate
Postgres query guarantees vector search and keyword search always agree on what's searchable, with
one source of truth instead of two that could drift apart.

## Why Reciprocal Rank Fusion

Vector search scores (Chroma's L2 distance, converted to a `1/(1+distance)` similarity purely for
display) and BM25 scores (unbounded term-frequency-weighted sums) live on completely unrelated
scales — there is no principled way to average or weight them directly. RRF sidesteps the problem
entirely by only using each result's **rank position** within its own method's list:

```
fused_score(chunk) = sum over each method that returned this chunk of  1 / (rrf_k + rank_in_that_list)
```

`rrf_k` defaults to `60` (the commonly-used default from the original RRF paper and how
Elasticsearch/OpenSearch configure it). A chunk found near the top of *both* lists gets the
largest combined score; a chunk found by only one method still contributes, just less. This is
also how "merge results" and "remove duplicates" both fall out of the same step: `fused_scores` is
keyed by `chunk_id`, so a chunk appearing in both the vector and keyword results is summed once,
not listed twice.

`HybridRetriever` pulls `candidate_pool_size` (default `50`) results from *each* method before
fusing — more than the final `top_k` — so fusion has enough material to surface a chunk that
ranked, say, 8th in vector search and 3rd in BM25, ahead of a chunk that ranked 1st in only one of
the two.

## Verified behavior

Run directly (temporary Chroma store, real OpenAI embeddings, no mocks) against a small six-item
corpus covering Fundamental Rights, DPSP, State elements, political parties, the Election
Commission, and one deliberately unrelated non-civics sentence:

- A query using the abbreviation `FR` (expanded to "Fundamental Rights" by
  [query-processing.md](query-processing.md) before reaching either search method) correctly
  ranked the Fundamental Rights chunk first.
- A query with **zero shared keywords** with its target chunk ("body that organizes voting and
  ensures elections are conducted properly") still surfaced the Election Commission chunk first —
  proof vector search is doing real work here, not just keyword overlap.
- The unrelated corpus item never appeared in the top results for any political-science query.
- Merged results never contained a duplicate `chunk_id`.
- Requesting `top_k=2` returned exactly 2 results.

## Known gaps / next steps

- Not wired into any API route yet — this is a library-level module only, same status as every
  RAG stage before [the ingestion pipeline](ingestion-pipeline.md) wired those in. Building a
  `/query` or `/search` endpoint (still excluded from the Knowledge Base API by design, see
  [knowledge-base-api.md](knowledge-base-api.md)) is a separate step.
- `BM25Index` is rebuilt from a full corpus scan on every construction — no persistence, caching,
  or incremental update. Fine for this project's corpus size (hundreds of chunks per book); would
  need revisiting at a much larger scale.
- Reranking is now a separate, optional stage — see [retrieval-reranker.md](retrieval-reranker.md)
  (`BM25Reranker` / `IReranker`) — chained manually after `retrieve()`, not automatic.
- No metadata filtering (e.g. restrict search to one document/unit/content_type) — both search
  methods run over the entire indexed corpus every time.
- `ChromaVectorIndex._distance_to_score` is a generic, display-only conversion; it is never used
  by the fusion math itself (see "Why Reciprocal Rank Fusion" above).
