import logging

from domain.entities.metadata_filter import MetadataFilter
from domain.entities.processed_query import ProcessedQuery
from domain.entities.scored_chunk import ScoredChunk
from domain.interfaces.keyword_index import IKeywordIndex
from domain.interfaces.retriever import IRetriever
from domain.interfaces.vector_index import IVectorIndex
from rag.retrieval.structural_relevance import structural_relevance_score

DEFAULT_CANDIDATE_POOL_SIZE = 50
DEFAULT_RRF_K = 60
DEFAULT_STRUCTURAL_BOOST_WEIGHT = 0.05

logger = logging.getLogger(__name__)


class HybridRetriever(IRetriever):
    """Combines ChromaDB vector search and BM25 keyword search via Reciprocal
    Rank Fusion (RRF). RRF fuses by each result's RANK within its own method's
    list, not by its raw score - vector distance and BM25 term-frequency
    scores live on entirely different, incomparable scales, so averaging or
    weighting the two raw scores directly would be meaningless. Summing
    1/(rrf_k + rank) per method sidesteps that scale mismatch entirely and
    naturally rewards a chunk found by both methods.

    Immediately after fusion (and before any reranking, which happens
    separately - see BM25Reranker), each fused score is additively boosted
    by a deterministic structural-relevance signal (see
    structural_relevance.py): query keywords echoed in a chunk's own
    heading/section/unit metadata outrank a chunk that only matches on body
    text, at equal semantic similarity. Additive rather than multiplicative
    on purpose - the boost is bounded to at most `structural_boost_weight`
    regardless of the base score's scale, which keeps it calibratable
    independently of RRF's own score range. This happens exactly once, here,
    before the top_k cut - not again in BM25Reranker, which would
    double-count the same signal."""

    def __init__(
        self,
        vector_index: IVectorIndex,
        keyword_index: IKeywordIndex,
        candidate_pool_size: int = DEFAULT_CANDIDATE_POOL_SIZE,
        rrf_k: int = DEFAULT_RRF_K,
        structural_boost_weight: float = DEFAULT_STRUCTURAL_BOOST_WEIGHT,
    ) -> None:
        self._vector_index = vector_index
        self._keyword_index = keyword_index
        self._candidate_pool_size = candidate_pool_size
        self._rrf_k = rrf_k
        self._structural_boost_weight = structural_boost_weight

    def retrieve(
        self,
        processed_query: ProcessedQuery,
        query_embedding: list[float],
        top_k: int,
        metadata_filter: MetadataFilter | None = None,
    ) -> list[ScoredChunk]:
        if top_k <= 0:
            return []

        vector_results = self._vector_index.search(
            query_embedding, top_k=self._candidate_pool_size, metadata_filter=metadata_filter
        )
        keyword_results = self._keyword_index.search(
            list(processed_query.keywords), top_k=self._candidate_pool_size, metadata_filter=metadata_filter
        )

        return self._reciprocal_rank_fusion(
            vector_results, keyword_results, top_k, query_keywords=processed_query.keywords
        )

    def _reciprocal_rank_fusion(
        self,
        vector_results: list[ScoredChunk],
        keyword_results: list[ScoredChunk],
        top_k: int,
        query_keywords: tuple[str, ...],
    ) -> list[ScoredChunk]:
        fused_scores: dict[str, float] = {}
        chunk_by_id: dict[str, ScoredChunk] = {}

        for result_list in (vector_results, keyword_results):
            for rank, result in enumerate(result_list, start=1):
                fused_scores[result.chunk_id] = fused_scores.get(result.chunk_id, 0.0) + 1.0 / (self._rrf_k + rank)
                chunk_by_id.setdefault(result.chunk_id, result)

        # Boost the full fused candidate set - before the top_k cut below -
        # so a structurally-relevant chunk can still be promoted into the
        # final result even if its unboosted fused rank fell just outside
        # top_k; boosting only the already-truncated list would be too late.
        final_scores = self._apply_structural_boost(fused_scores, chunk_by_id, query_keywords)

        ranked_ids = sorted(final_scores, key=lambda chunk_id: final_scores[chunk_id], reverse=True)[:top_k]
        return [
            ScoredChunk(
                chunk_id=chunk_id,
                text=chunk_by_id[chunk_id].text,
                metadata=chunk_by_id[chunk_id].metadata,
                score=final_scores[chunk_id],
            )
            for chunk_id in ranked_ids
        ]

    def _apply_structural_boost(
        self,
        fused_scores: dict[str, float],
        chunk_by_id: dict[str, ScoredChunk],
        query_keywords: tuple[str, ...],
    ) -> dict[str, float]:
        final_scores: dict[str, float] = {}
        for chunk_id, base_score in fused_scores.items():
            structural_score = structural_relevance_score(query_keywords, chunk_by_id[chunk_id].metadata)
            boost = self._structural_boost_weight * structural_score
            final_score = base_score + boost
            final_scores[chunk_id] = final_score
            logger.debug(
                "structural_boost chunk_id=%s base_score=%.6f structural_score=%.4f boost=%.6f final_score=%.6f",
                chunk_id,
                base_score,
                structural_score,
                boost,
                final_score,
            )
        return final_scores
