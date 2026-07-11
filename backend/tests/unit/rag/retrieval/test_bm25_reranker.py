import logging

from domain.entities.processed_query import ProcessedQuery
from domain.entities.scored_chunk import ScoredChunk
from rag.retrieval.bm25_reranker import BM25Reranker


def _query(keywords: tuple[str, ...]) -> ProcessedQuery:
    text = " ".join(keywords) if keywords else ""
    return ProcessedQuery(original_query=text, normalized_query=text, keywords=keywords)


def _chunk(chunk_id: str, text: str, score: float = 0.0) -> ScoredChunk:
    return ScoredChunk(chunk_id=chunk_id, text=text, metadata={}, score=score)


class TestPreExistingBehaviourUnchanged:
    """Regression baseline: everything that already worked must keep working
    exactly as before - this fix only changes the all-zero-overlap case."""

    def test_empty_chunks_returns_empty_list(self):
        result = BM25Reranker().rerank(_query(("rights",)), [], top_k=5)
        assert result == []

    def test_non_positive_top_k_returns_empty_list(self):
        chunks = [_chunk("c1", "fundamental rights are protected")]
        assert BM25Reranker().rerank(_query(("rights",)), chunks, top_k=0) == []
        assert BM25Reranker().rerank(_query(("rights",)), chunks, top_k=-1) == []

    def test_no_keywords_returns_input_order_truncated_to_top_k(self):
        chunks = [_chunk("c1", "alpha"), _chunk("c2", "beta"), _chunk("c3", "gamma")]

        result = BM25Reranker().rerank(_query(()), chunks, top_k=2)

        assert [r.chunk_id for r in result] == ["c1", "c2"]

    def test_full_keyword_overlap_reranks_by_bm25_score(self):
        # A third, keyword-free chunk keeps this candidate pool's IDF for
        # "rights" positive (BM25's IDF can go negative once a keyword
        # appears in every candidate of a very small pool, inverting the
        # intuitive "more occurrences = more relevant" ordering - see the
        # reranker's own docstring/comments on this).
        keywords = ("rights",)
        chunks = [
            _chunk("weak", "a passing mention of rights among many unrelated topics here and there"),
            _chunk("strong", "rights rights rights - a chunk entirely about rights"),
            _chunk("unrelated", "the weather today is pleasant and sunny with clear skies"),
        ]

        result = BM25Reranker().rerank(_query(keywords), chunks, top_k=2)

        assert [r.chunk_id for r in result] == ["strong", "weak"]

    def test_partial_keyword_overlap_still_drops_non_overlapping_candidates(self):
        """Existing, intentional behavior (see rag-pipeline.md's documented
        zero-score-padding fix) - a candidate with genuinely zero lexical
        overlap, alongside others that DO overlap, is still dropped. The new
        fallback must only trigger when EVERY candidate has zero overlap,
        not when some do and some don't."""
        keywords = ("rights",)
        chunks = [
            _chunk("relevant", "fundamental rights are enforceable"),
            _chunk("unrelated", "the weather today is pleasant"),
        ]

        result = BM25Reranker().rerank(_query(keywords), chunks, top_k=5)

        assert [r.chunk_id for r in result] == ["relevant"]


class TestZeroOverlapFallback:
    """The fix: total keyword-overlap failure must fall back to the incoming
    HybridRetriever order instead of discarding every candidate."""

    def test_single_candidate_zero_overlap_falls_back_instead_of_empty(self):
        query = _query(("body", "organizes", "voting", "elections"))
        chunks = [_chunk("ec1", "The Election Commission supervises and controls the electoral process.")]

        result = BM25Reranker().rerank(query, chunks, top_k=5)

        assert result == chunks

    def test_multiple_candidates_zero_overlap_falls_back_to_original_order(self):
        query = _query(("photosynthesis", "chlorophyll"))
        chunks = [
            _chunk("c1", "The state has population, territory, government and sovereignty."),
            _chunk("c2", "Fundamental Duties were added by the 42nd Amendment."),
            _chunk("c3", "John Locke argued for the consent of the governed."),
        ]

        result = BM25Reranker().rerank(query, chunks, top_k=5)

        assert result == chunks

    def test_fallback_respects_top_k_truncation(self):
        query = _query(("photosynthesis",))
        chunks = [_chunk("c1", "alpha content"), _chunk("c2", "beta content"), _chunk("c3", "gamma content")]

        result = BM25Reranker().rerank(query, chunks, top_k=2)

        assert result == chunks[:2]

    def test_fallback_preserves_original_scores_and_metadata_untouched(self):
        """The fallback must return the exact incoming ScoredChunk objects
        (HybridRetriever's fused/boosted order and scores), not rebuilt ones
        with a fresh (and here, meaningless) BM25 score."""
        query = _query(("photosynthesis",))
        chunk = ScoredChunk(chunk_id="c1", text="unrelated body text", metadata={"unit": "unit_4"}, score=0.0456)

        result = BM25Reranker().rerank(query, [chunk], top_k=5)

        assert result == [chunk]
        assert result[0].score == 0.0456
        assert result[0].metadata == {"unit": "unit_4"}

    def test_never_returns_empty_when_input_chunks_is_non_empty(self):
        """The core guarantee: semantically relevant (i.e. already-retrieved)
        chunks are never discarded outright just because none of them share
        a literal keyword with the query."""
        query = _query(("nonexistent", "keywords", "here"))
        chunks = [_chunk("c1", "completely different vocabulary")]

        result = BM25Reranker().rerank(query, chunks, top_k=5)

        assert result != []
        assert len(result) == 1

    def test_fallback_logs_for_debugging_and_evaluation(self, caplog):
        query = _query(("photosynthesis",))
        chunks = [_chunk("c1", "unrelated body text")]

        with caplog.at_level(logging.DEBUG, logger="rag.retrieval.bm25_reranker"):
            BM25Reranker().rerank(query, chunks, top_k=5)

        messages = [r.getMessage() for r in caplog.records]
        assert any("fall" in message.lower() for message in messages)
