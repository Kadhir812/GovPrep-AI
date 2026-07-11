import time

from core.rag_metrics import rag_bm25_latency_seconds
from domain.entities.metadata_filter import MetadataFilter
from domain.entities.scored_chunk import ScoredChunk
from domain.interfaces.keyword_index import IKeywordIndex


class InstrumentedKeywordIndex(IKeywordIndex):
    """Prometheus decorator around an IKeywordIndex (BM25): times search()
    into rag_bm25_latency_seconds without altering the wrapped index's
    behavior."""

    def __init__(self, inner: IKeywordIndex) -> None:
        self._inner = inner

    def search(
        self, keywords: list[str], top_k: int, metadata_filter: MetadataFilter | None = None
    ) -> list[ScoredChunk]:
        start_time = time.perf_counter()
        try:
            return self._inner.search(keywords, top_k, metadata_filter=metadata_filter)
        finally:
            rag_bm25_latency_seconds.observe(time.perf_counter() - start_time)
