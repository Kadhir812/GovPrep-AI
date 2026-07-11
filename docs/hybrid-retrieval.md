# Knowledge Base — Hybrid Retrieval

Combines ChromaDB vector search and BM25 keyword search into one ranked, deduplicated result list.
No reranking model and no LLM call happen anywhere in this module — fusion is pure arithmetic
(Reciprocal Rank Fusion) over two independently-ranked candidate lists.

## Layers

| Layer | Path | Responsibility |
|---|---|---|
| Domain entities | `backend/domain/entities/{indexed_chunk,scored_chunk,metadata_filter}.py` | `IndexedChunk` (id, text, metadata), `ScoredChunk` (+ `score`), `MetadataFilter` (see [metadata-filtering.md](metadata-filtering.md)) |
| Domain interfaces | `backend/domain/interfaces/{vector_index,keyword_index}.py` | `IVectorIndex` (+ `count()`), `IKeywordIndex` — both `search()` signatures take an optional `metadata_filter: MetadataFilter \| None` |
| Vector search | `backend/rag/retrieval/vector_index.py` | `ChromaVectorIndex` — read side of the embedded Chroma store; translates `MetadataFilter` into Chroma's native `where` |
| Keyword search | `backend/rag/retrieval/bm25_index.py` | `BM25Index` — `rank_bm25.BM25Okapi` over an in-memory corpus; applies `MetadataFilter.matches()` per candidate |
| BM25 corpus cache | `backend/rag/retrieval/bm25_index_cache.py` | `Bm25IndexCache`, `get_cached_bm25_index()` — see [bm25-caching.md](bm25-caching.md) |
| Structural relevance | `backend/rag/retrieval/structural_relevance.py` | `structural_relevance_score()` — heading/section/unit boost, see below |
| Fusion | `backend/rag/retrieval/hybrid_retriever.py` | `HybridRetriever` — RRF merge, dedup, top-k, then structural-relevance boost |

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
# In production DI (api/v1/dependencies/{study,tests}.py), use
# get_cached_bm25_index(vector_index, ...) instead of constructing BM25Index
# directly - see bm25-caching.md.
retriever = HybridRetriever(vector_index=vector_index, keyword_index=keyword_index)

embedder = OpenAIEmbeddingService(api_key=settings.openai_api_key)
processed_query = QueryProcessor().process("What is FR?")
query_embedding = embedder.embed_query(processed_query.normalized_query)

results = retriever.retrieve(processed_query, query_embedding, top_k=5)
# Optionally scope the search: retriever.retrieve(processed_query, query_embedding,
# top_k=5, metadata_filter=MetadataFilter(equals={"content_type": "concept"}))
# See metadata-filtering.md.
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

## Metadata filtering

Both `search()` methods accept an optional `metadata_filter: MetadataFilter | None`, forwarded
unchanged by `HybridRetriever.retrieve()` to both the vector and keyword index so a filter always
constrains both methods identically. `ChromaVectorIndex` translates a `MetadataFilter` into
Chroma's native `where` clause (the only place that syntax appears); `BM25Index` applies the same
filter as a plain Python equality check (`MetadataFilter.matches()`) over each candidate's
metadata. `None` (the default everywhere) means no filtering — behavior is unchanged from before
this existed. Full design, the `MetadataFilter` dataclass, and `FilterBuilder` (which is the only
thing allowed to construct one) are in [metadata-filtering.md](metadata-filtering.md).

## Structural relevance boosting

Immediately after RRF fusion and before the `top_k` cut (not again in the reranker — see
[retrieval-reranker.md](retrieval-reranker.md) — to avoid double-counting the same signal), each
fused score is additively boosted by `structural_relevance_score()`
(`rag/retrieval/structural_relevance.py`): a query term echoed in a chunk's own
`heading`/`section`/`unit` metadata outranks a chunk that only matches on body text, at equal
semantic similarity (e.g. a section titled "Essential Elements of State" should outrank a "John
Locke" chunk for the query "Elements of State", even with similar vector/BM25 scores). Scored via
normalized (Jaccard) token overlap between query keywords and each field's tokens, giving
precedence to the *most specific* field with any overlap (heading, then section, then unit) rather
than summing all three — a chunk's heading is a stronger signal than its broader unit title, and
they're hierarchically nested, so summing would double-count one underlying match. Generic
document-structure words (`"unit"`, `"section"` as literal tokens) and pure numbers are stripped
before comparing, so the mechanism never depends on any subject-specific vocabulary — it works
identically for History, Economics, Geography, Science, Commerce, or Political Science content.
Additive (not multiplicative) and bounded by `structural_boost_weight` (default `0.05`,
constructor-configurable on `HybridRetriever`), so it's calibratable independently of RRF's own
score scale. Every chunk's base score, boost, and final score are logged at `DEBUG`
(`rag.retrieval.hybrid_retriever`) for evaluation.

## Configuration

`candidate_pool_size` and `rrf_k` are `HybridRetriever` constructor parameters, now sourced from
`Settings.retrieval_candidate_pool_size` / `retrieval_rrf_k`
(`RETRIEVAL_CANDIDATE_POOL_SIZE` / `RETRIEVAL_RRF_K` env vars) in production DI rather than
hardcoded — defaults (`50` / `60`) are unchanged, this only moved where the values live. Query
expansion and metadata filtering are similarly toggled via `retrieval_query_expansion_enabled` /
`retrieval_metadata_filtering_enabled` (both default `true`, matching prior always-on behavior) —
see [query-expansion.md](query-expansion.md) and [metadata-filtering.md](metadata-filtering.md).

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
- ~~`BM25Index` is rebuilt from a full corpus scan on every construction~~ — **resolved** in
  production DI via `get_cached_bm25_index()` (see [bm25-caching.md](bm25-caching.md)), a
  process-level cache reused while the collection's chunk count is unchanged. `BM25Index` itself
  is still rebuilt-on-construction by design (no persistence/incremental update inside the class
  itself) — the cache sits in front of it, not inside it.
- Reranking is now a separate, optional stage — see [retrieval-reranker.md](retrieval-reranker.md)
  (`BM25Reranker` / `IReranker`) — chained manually after `retrieve()`, not automatic.
- ~~No metadata filtering~~ — **resolved**, see "Metadata filtering" above.
- `ChromaVectorIndex._distance_to_score` is a generic, display-only conversion; it is never used
  by the fusion math itself (see "Why Reciprocal Rank Fusion" above).
- Structural relevance boosting's own accepted tradeoff: a query that incidentally shares a word
  with an unrelated unit/section title can get a small undeserved boost — mitigated (unit weighted
  lowest, boost capped by `structural_boost_weight`) but not eliminated.
