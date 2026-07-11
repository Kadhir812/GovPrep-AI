import time

from core.rag_metrics import rag_vector_search_latency_seconds
from domain.entities.indexed_chunk import IndexedChunk
from domain.entities.metadata_filter import MetadataFilter
from domain.entities.scored_chunk import ScoredChunk
from domain.interfaces.vector_index import IVectorIndex


class InstrumentedVectorIndex(IVectorIndex):
    """Prometheus decorator around an IVectorIndex: times search() into
    rag_vector_search_latency_seconds without altering the wrapped index's
    behavior. get_all() passes straight through - it isn't the per-query
    search path this metric targets."""

    def __init__(self, inner: IVectorIndex) -> None:
        self._inner = inner

    def search(
        self, query_embedding: list[float], top_k: int, metadata_filter: MetadataFilter | None = None
    ) -> list[ScoredChunk]:
        start_time = time.perf_counter()
        try:
            return self._inner.search(query_embedding, top_k, metadata_filter=metadata_filter)
        finally:
            rag_vector_search_latency_seconds.observe(time.perf_counter() - start_time)

    def get_all(self) -> list[IndexedChunk]:
        return self._inner.get_all()

    def count(self) -> int:
        return self._inner.count()
