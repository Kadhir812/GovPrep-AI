import threading

from domain.entities.indexed_chunk import IndexedChunk
from domain.interfaces.vector_index import IVectorIndex
from rag.retrieval.bm25_index import BM25Index
from rag.retrieval.bm25_index_cache import Bm25IndexCache, get_cached_bm25_index


class _CountingVectorIndex(IVectorIndex):
    """Records how many times the expensive get_all() and the cheap count()
    were called - the whole point of the cache is that get_all() should NOT
    be called again when the count hasn't changed."""

    def __init__(self, chunks: list[IndexedChunk]) -> None:
        self._chunks = chunks
        self.get_all_calls = 0
        self.count_calls = 0

    def search(self, query_embedding, top_k, metadata_filter=None):
        return []

    def get_all(self) -> list[IndexedChunk]:
        self.get_all_calls += 1
        return list(self._chunks)

    def count(self) -> int:
        self.count_calls += 1
        return len(self._chunks)


def _chunks(n: int) -> list[IndexedChunk]:
    # Each chunk carries a unique marker word (not shared with any sibling),
    # so a targeted single-chunk search stays meaningful (positive BM25 IDF)
    # no matter how large or uniform the rest of the corpus is.
    return [IndexedChunk(id=f"c{i}", text=f"generic body content uniqueword{i}", metadata={}) for i in range(n)]


class TestReuseWhileUnchanged:
    def test_second_call_reuses_the_same_bm25_index_instance(self):
        cache = Bm25IndexCache()
        vector_index = _CountingVectorIndex(_chunks(5))

        first = cache.get_or_build(vector_index, "key")
        second = cache.get_or_build(vector_index, "key")

        assert first is second

    def test_get_all_is_not_called_again_when_count_is_unchanged(self):
        cache = Bm25IndexCache()
        vector_index = _CountingVectorIndex(_chunks(5))

        cache.get_or_build(vector_index, "key")
        cache.get_or_build(vector_index, "key")
        cache.get_or_build(vector_index, "key")

        assert vector_index.get_all_calls == 1

    def test_count_is_checked_on_every_call_even_when_reused(self):
        """The cheap invalidation check still runs every time - only the
        expensive rebuild is skipped."""
        cache = Bm25IndexCache()
        vector_index = _CountingVectorIndex(_chunks(5))

        cache.get_or_build(vector_index, "key")
        cache.get_or_build(vector_index, "key")

        assert vector_index.count_calls == 2

    def test_returned_index_behaves_like_a_normal_bm25_index(self):
        """Retrieval behavior is unchanged - the cached instance is a real,
        fully-functional BM25Index, not a stub. Uses a corpus where the
        search term appears in only some documents (not all), so BM25's IDF
        stays positive rather than the degenerate all-documents-share-the-
        term case."""
        mixed_corpus = [
            IndexedChunk(id="c1", text="fundamental rights are protected", metadata={}),
            IndexedChunk(id="c2", text="fundamental rights are enforceable", metadata={}),
            IndexedChunk(id="c3", text="the weather today is pleasant", metadata={}),
        ]
        cache = Bm25IndexCache()
        vector_index = _CountingVectorIndex(mixed_corpus)

        index = cache.get_or_build(vector_index, "key")

        assert isinstance(index, BM25Index)
        results = index.search(["rights"], top_k=5)
        assert {r.chunk_id for r in results} == {"c1", "c2"}


class TestAutomaticInvalidationOnCountChange:
    def test_changed_count_triggers_a_rebuild(self):
        cache = Bm25IndexCache()
        vector_index = _CountingVectorIndex(_chunks(5))

        first = cache.get_or_build(vector_index, "key")
        vector_index._chunks = _chunks(6)  # simulate a new upload
        second = cache.get_or_build(vector_index, "key")

        assert first is not second
        assert vector_index.get_all_calls == 2

    def test_rebuilt_index_reflects_the_new_corpus_size(self):
        cache = Bm25IndexCache()
        vector_index = _CountingVectorIndex(_chunks(3))

        cache.get_or_build(vector_index, "key")
        vector_index._chunks = _chunks(10)
        rebuilt = cache.get_or_build(vector_index, "key")

        # "uniqueword9" only exists in the 10-chunk corpus, not the original
        # 3-chunk one - finding it proves the rebuild actually picked up the
        # larger corpus, not a stale cached one.
        results = rebuilt.search(["uniqueword9"], top_k=5)
        assert {r.chunk_id for r in results} == {"c9"}

    def test_a_third_call_after_rebuild_reuses_the_new_index_again(self):
        cache = Bm25IndexCache()
        vector_index = _CountingVectorIndex(_chunks(5))

        cache.get_or_build(vector_index, "key")
        vector_index._chunks = _chunks(6)
        second = cache.get_or_build(vector_index, "key")
        third = cache.get_or_build(vector_index, "key")

        assert second is third
        assert vector_index.get_all_calls == 2  # one initial build + one rebuild, no more


class TestCacheKeyIsolation:
    def test_different_cache_keys_are_independent(self):
        cache = Bm25IndexCache()
        vector_index_a = _CountingVectorIndex(_chunks(5))
        vector_index_b = _CountingVectorIndex(_chunks(5))

        index_a = cache.get_or_build(vector_index_a, "collection-a")
        index_b = cache.get_or_build(vector_index_b, "collection-b")

        assert index_a is not index_b
        assert vector_index_a.get_all_calls == 1
        assert vector_index_b.get_all_calls == 1


class TestManualInvalidation:
    def test_invalidate_specific_key_forces_a_rebuild(self):
        cache = Bm25IndexCache()
        vector_index = _CountingVectorIndex(_chunks(5))

        first = cache.get_or_build(vector_index, "key")
        cache.invalidate("key")
        second = cache.get_or_build(vector_index, "key")

        assert first is not second
        assert vector_index.get_all_calls == 2

    def test_invalidate_all_clears_every_key(self):
        cache = Bm25IndexCache()
        vector_index_a = _CountingVectorIndex(_chunks(5))
        vector_index_b = _CountingVectorIndex(_chunks(5))
        cache.get_or_build(vector_index_a, "a")
        cache.get_or_build(vector_index_b, "b")

        cache.invalidate()

        cache.get_or_build(vector_index_a, "a")
        cache.get_or_build(vector_index_b, "b")
        assert vector_index_a.get_all_calls == 2
        assert vector_index_b.get_all_calls == 2


class TestThreadSafety:
    def test_concurrent_calls_build_exactly_once(self):
        cache = Bm25IndexCache()
        vector_index = _CountingVectorIndex(_chunks(50))
        results: list[BM25Index] = []

        def worker():
            results.append(cache.get_or_build(vector_index, "key"))

        threads = [threading.Thread(target=worker) for _ in range(20)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        assert len({id(result) for result in results}) == 1
        assert vector_index.get_all_calls == 1


class TestProcessLevelAccessor:
    def test_get_cached_bm25_index_shares_state_across_calls(self):
        """get_cached_bm25_index uses one module-level singleton, so two
        callers pointed at the same persist_dir/collection_name (e.g. the
        Study Agent and Test Agent DI wiring) share one cached index."""
        vector_index = _CountingVectorIndex(_chunks(5))

        first = get_cached_bm25_index(vector_index, "storage/chroma", "textbook_chunks_test_marker")
        second = get_cached_bm25_index(vector_index, "storage/chroma", "textbook_chunks_test_marker")

        assert first is second
        assert vector_index.get_all_calls == 1
