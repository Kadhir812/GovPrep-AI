import time

from core.rag_metrics import rag_chunks_retrieved, rag_reranker_latency_seconds
from domain.entities.processed_query import ProcessedQuery
from domain.entities.scored_chunk import ScoredChunk
from domain.interfaces.reranker import IReranker


class InstrumentedReranker(IReranker):
    """Prometheus decorator around an IReranker: times rerank() into
    rag_reranker_latency_seconds and records the resulting chunk count into
    rag_chunks_retrieved, without altering the wrapped reranker's behavior."""

    def __init__(self, inner: IReranker) -> None:
        self._inner = inner

    def rerank(self, query: ProcessedQuery, chunks: list[ScoredChunk], top_k: int = 5) -> list[ScoredChunk]:
        start_time = time.perf_counter()
        try:
            reranked = self._inner.rerank(query, chunks, top_k)
        finally:
            rag_reranker_latency_seconds.observe(time.perf_counter() - start_time)

        rag_chunks_retrieved.set(len(reranked))
        return reranked
