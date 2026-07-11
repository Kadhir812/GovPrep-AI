# Knowledge Base — BM25 Process-Level Cache

Eliminates the redundant full-corpus fetch + `BM25Okapi` rebuild that used to happen on **every
single request** — the documented, accepted-at-the-time tradeoff in
[hybrid-retrieval.md](hybrid-retrieval.md). Pure performance optimization: retrieval/ranking
behavior is unchanged, since the cache returns the same kind of fully-functional `BM25Index`
either way.

## Layers

| Layer | Path | Responsibility |
|---|---|---|
| Cheap invalidation signal | `domain/interfaces/vector_index.py` | `IVectorIndex.count()` — metadata-only chunk count, deliberately separate from `get_all()` |
| Cache | `backend/rag/retrieval/bm25_index_cache.py` | `Bm25IndexCache`, `get_cached_bm25_index()` (process-level singleton accessor) |
| Wiring | `backend/api/v1/dependencies/{study,tests}.py` | Both call `get_cached_bm25_index(vector_index, persist_dir, collection_name)` instead of constructing `BM25Index` directly |
| Benchmark | `backend/scripts/retrieval_eval/benchmark_bm25_cache.py` | Runnable timing comparison, cached vs. rebuild-every-time |

## How it works

`Bm25IndexCache.get_or_build(vector_index, cache_key)`:
1. Calls `vector_index.count()` — a cheap, metadata-only Chroma lookup (`collection.count()`), not
   a full document/embedding fetch.
2. If a cached entry exists for `cache_key` and its recorded chunk count matches the current
   count, returns the **same** `BM25Index` instance — no rebuild.
3. Otherwise (first call, or the count changed — an upload/delete/re-ingestion happened), fetches
   `vector_index.get_all()`, builds a fresh `BM25Index`, caches it keyed by the *count actually
   reflected in the data just fetched* (not the separately-queried count, in case of a race), and
   returns it.

A `threading.Lock` guards the whole check-and-maybe-rebuild step, so concurrent requests can't
double-build or observe a half-updated cache entry.

`get_cached_bm25_index(vector_index, persist_dir, collection_name)` is the module-level accessor
production code calls; it delegates to one shared module-level `Bm25IndexCache` instance, so every
caller pointed at the same `(persist_dir, collection_name)` — today, both the Study Agent and Test
Agent DI wiring — shares one cached index for the lifetime of the running process (Python only
executes a module once per process, so both `api/v1/dependencies/study.py` and `.../tests.py`
importing the same module share the same singleton).

## Why `count()`, not `get_all()`, for the invalidation check

Checking "has the collection changed" by calling `get_all()` (as a naive cache might) would still
pay the expensive fetch on every single request, defeating the point. `count()` is the cheap signal
the task's own framing implies ("invalidate when the indexed document count changes") — it's a
metadata-only lookup Chroma already computes internally.

Adding `count()` required updating **every** `IVectorIndex` implementer, learned the hard way from
an earlier oversight in this same codebase (`InstrumentedVectorIndex`/`InstrumentedKeywordIndex`
missed a signature change once before): `ChromaVectorIndex.count()` (returns
`self._collection.count()`, already computed internally by `search()`), `InstrumentedVectorIndex`
(passthrough, no new metric), and the test fakes in `test_hybrid_retriever.py` /
`test_hybrid_retriever_structural_boost.py`.

## Verified behavior

12 unit tests: reuse across repeated calls (`get_all()` invoked exactly once), the cheap `count()`
check still running on every call, automatic rebuild on a changed count (and that the call *after*
a rebuild reuses the new index rather than rebuilding again), cache-key isolation between
different collections, manual `invalidate()` (single key and clear-all), a 20-thread concurrent
test proving exactly one build happens, and confirmation the module-level singleton genuinely
shares state across independent `get_cached_bm25_index()` calls.

`scripts/retrieval_eval/benchmark_bm25_cache.py` (synthetic in-memory corpus, no real Chroma, so
it isolates the rebuild cost specifically): at 800 chunks / 20 simulated requests, **18.5x** overall
speedup; at 2000 chunks / 50 requests, **51.2x** — the speedup scales with request count, since the
cache pays the rebuild cost exactly once regardless of how many requests follow.

## Known gaps / next steps

- `BM25Index` itself is still rebuilt-on-construction by design (no persistence or incremental
  update inside the class) — the cache sits in front of it, not inside it; a genuinely incremental
  BM25 index would need `bm25_index.py` itself to change, which this task deliberately didn't do.
- The cache never evicts old entries for keys no longer in use (not a concern at this app's scale
  — one collection in practice).
- No manual "force rebuild" admin endpoint wired to `Bm25IndexCache.invalidate()` yet — it exists
  and is tested, but nothing in the API surface calls it.
