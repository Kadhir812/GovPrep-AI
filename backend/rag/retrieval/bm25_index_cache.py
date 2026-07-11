import threading
from dataclasses import dataclass

from domain.interfaces.vector_index import IVectorIndex
from rag.retrieval.bm25_index import BM25Index


@dataclass
class _CacheEntry:
    chunk_count: int
    bm25_index: BM25Index


class Bm25IndexCache:
    """Process-level cache of BM25Index instances, keyed by which Chroma
    collection they were built from. `bm25_index.py` itself is unchanged -
    this only decides whether to reuse a previously-built BM25Index or
    construct a new one, so the ranking/search behavior of the returned
    index is identical either way (same IKeywordIndex, same corpus, same
    BM25Okapi math). Purely a performance optimization: it eliminates the
    redundant "full Chroma scan + rebuild the whole inverted index" cost
    that used to happen on every single request (see hybrid-retrieval.md's
    documented "rebuilt per request" tradeoff), by reusing the existing
    index while the collection is unchanged.

    Invalidation is automatic and cheap: `IVectorIndex.count()` is a
    metadata-only lookup (no document/embedding fetch), so checking whether
    a rebuild is needed costs nothing close to the rebuild itself. A changed
    count (upload, delete, re-ingestion) triggers exactly one rebuild; every
    other caller sharing this cache then reuses that new result.

    A single `threading.Lock` guards the check-and-maybe-rebuild critical
    section so concurrent requests can't race into duplicate rebuilds or
    observe a half-updated cache entry."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._entries: dict[str, _CacheEntry] = {}

    def get_or_build(self, vector_index: IVectorIndex, cache_key: str) -> BM25Index:
        with self._lock:
            current_count = vector_index.count()
            entry = self._entries.get(cache_key)
            if entry is not None and entry.chunk_count == current_count:
                return entry.bm25_index

            indexed_chunks = vector_index.get_all()
            bm25_index = BM25Index(corpus=indexed_chunks)
            # Cache the count actually reflected in the data just fetched,
            # not the separately-queried `current_count` - if a write landed
            # between the two calls, this keeps the cache self-consistent
            # with what it's actually holding rather than propagating a
            # possible one-off mismatch.
            self._entries[cache_key] = _CacheEntry(chunk_count=len(indexed_chunks), bm25_index=bm25_index)
            return bm25_index

    def invalidate(self, cache_key: str | None = None) -> None:
        """Manual invalidation - not needed for the automatic count-based
        path, but useful for tests or an explicit admin "force rebuild"."""
        with self._lock:
            if cache_key is None:
                self._entries.clear()
            else:
                self._entries.pop(cache_key, None)


_process_cache = Bm25IndexCache()


def get_cached_bm25_index(vector_index: IVectorIndex, persist_dir: str, collection_name: str) -> BM25Index:
    """Process-level accessor for DI wiring: every caller pointed at the
    same (persist_dir, collection_name) shares one cached BM25Index for the
    lifetime of the running process, rebuilt only when that collection's
    chunk count changes."""
    cache_key = f"{persist_dir}::{collection_name}"
    return _process_cache.get_or_build(vector_index, cache_key)


def invalidate_cached_bm25_index(persist_dir: str, collection_name: str) -> None:
    """Force the next request to rebuild. Needed after operations that change
    a collection's *content* without changing its chunk count (re-indexing a
    document into the same number of chunks, metadata backfills) - the
    automatic count-based check cannot see those."""
    _process_cache.invalidate(f"{persist_dir}::{collection_name}")
