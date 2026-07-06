from domain.entities.processed_query import ProcessedQuery
from domain.entities.scored_chunk import ScoredChunk
from domain.interfaces.keyword_index import IKeywordIndex
from domain.interfaces.retriever import IRetriever
from domain.interfaces.vector_index import IVectorIndex

DEFAULT_CANDIDATE_POOL_SIZE = 50
DEFAULT_RRF_K = 60


class HybridRetriever(IRetriever):
    """Combines ChromaDB vector search and BM25 keyword search via Reciprocal
    Rank Fusion (RRF). RRF fuses by each result's RANK within its own method's
    list, not by its raw score - vector distance and BM25 term-frequency
    scores live on entirely different, incomparable scales, so averaging or
    weighting the two raw scores directly would be meaningless. Summing
    1/(rrf_k + rank) per method sidesteps that scale mismatch entirely and
    naturally rewards a chunk found by both methods."""

    def __init__(
        self,
        vector_index: IVectorIndex,
        keyword_index: IKeywordIndex,
        candidate_pool_size: int = DEFAULT_CANDIDATE_POOL_SIZE,
        rrf_k: int = DEFAULT_RRF_K,
    ) -> None:
        self._vector_index = vector_index
        self._keyword_index = keyword_index
        self._candidate_pool_size = candidate_pool_size
        self._rrf_k = rrf_k

    def retrieve(self, processed_query: ProcessedQuery, query_embedding: list[float], top_k: int) -> list[ScoredChunk]:
        if top_k <= 0:
            return []

        vector_results = self._vector_index.search(query_embedding, top_k=self._candidate_pool_size)
        keyword_results = self._keyword_index.search(list(processed_query.keywords), top_k=self._candidate_pool_size)

        return self._reciprocal_rank_fusion(vector_results, keyword_results, top_k)

    def _reciprocal_rank_fusion(
        self, vector_results: list[ScoredChunk], keyword_results: list[ScoredChunk], top_k: int
    ) -> list[ScoredChunk]:
        fused_scores: dict[str, float] = {}
        chunk_by_id: dict[str, ScoredChunk] = {}

        for result_list in (vector_results, keyword_results):
            for rank, result in enumerate(result_list, start=1):
                fused_scores[result.chunk_id] = fused_scores.get(result.chunk_id, 0.0) + 1.0 / (self._rrf_k + rank)
                chunk_by_id.setdefault(result.chunk_id, result)

        ranked_ids = sorted(fused_scores, key=lambda chunk_id: fused_scores[chunk_id], reverse=True)[:top_k]
        return [
            ScoredChunk(
                chunk_id=chunk_id,
                text=chunk_by_id[chunk_id].text,
                metadata=chunk_by_id[chunk_id].metadata,
                score=fused_scores[chunk_id],
            )
            for chunk_id in ranked_ids
        ]
