from agents.study.models.response import StudyAgentResponse
from domain.entities.generated_answer import GeneratedAnswer
from domain.entities.rag_retrieval_result import RagRetrievalResult
from domain.entities.scored_chunk import ScoredChunk
from domain.entities.source_citation import SourceCitation


class StudyResponseFormatter:
    """Assembles the Study Agent's final response from what earlier steps
    already produced - StudyAnswerGenerator's GeneratedAnswer and
    AgenticRagRetrieval's RagRetrievalResult. No retrieval and no LLM call
    happen here: `related_topics` and `confidence_score` are both derived
    deterministically from fields already present on the inputs, the same
    "best-effort display value, not a validated contract" philosophy used by
    build_citation_label and CitationGenerator."""

    def format(self, generated_answer: GeneratedAnswer, retrieval_result: RagRetrievalResult) -> StudyAgentResponse:
        return StudyAgentResponse(
            answer=generated_answer.answer,
            citations=self._select_citations(generated_answer, retrieval_result.citations),
            related_topics=self._extract_related_topics(retrieval_result.retrieved_chunks),
            retrieved_chunks=retrieval_result.retrieved_chunks,
            confidence_score=self._compute_confidence_score(generated_answer, retrieval_result.retrieved_chunks),
        )

    @staticmethod
    def _select_citations(
        generated_answer: GeneratedAnswer, all_citations: tuple[SourceCitation, ...]
    ) -> tuple[SourceCitation, ...]:
        """Show only the sources the model actually cited (`citations_used`),
        not every retrieved chunk - a retrieved-but-unused chunk (e.g. a
        same-keyword match from an unrelated unit) previously showed up in
        every answer's source list regardless of whether the prose ever
        referenced it. Falls back to the full retrieved list only when the
        model cited nothing at all, matching _compute_confidence_score's own
        "cited chunks, else all chunks" fallback below - an empty citation
        list would otherwise make a real, evidenced answer look sourceless."""
        cited_chunk_ids = {citation.chunk_id for citation in generated_answer.citations}
        filtered = tuple(citation for citation in all_citations if citation.chunk_id in cited_chunk_ids)
        return filtered or all_citations

    @staticmethod
    def _extract_related_topics(chunks: tuple[ScoredChunk, ...]) -> tuple[str, ...]:
        """Distinct section/heading/unit labels across the retrieved chunks,
        first-seen order, deduped - the topics retrieval actually surfaced as
        relevant to the question, not a separately-computed or LLM-suggested
        list."""
        topics: list[str] = []
        seen: set[str] = set()
        for chunk in chunks:
            topic = chunk.metadata.get("section") or chunk.metadata.get("heading") or chunk.metadata.get("unit")
            if not topic:
                continue
            topic_str = str(topic)
            if topic_str in seen:
                continue
            seen.add(topic_str)
            topics.append(topic_str)
        return tuple(topics)

    @staticmethod
    def _compute_confidence_score(generated_answer: GeneratedAnswer, chunks: tuple[ScoredChunk, ...]) -> float:
        """0.0 whenever the model itself judged the evidence insufficient
        (`sufficient_evidence`) or nothing was retrieved at all - that
        judgment is the strongest signal already available, so it fully
        overrides everything else. Otherwise, the retrieval strength behind
        the answer: the highest fused retrieval score among the chunks the
        model actually cited (falling back to all retrieved chunks if none
        were cited), squashed from the unbounded RRF scale into (0, 1) via
        score / (score + 1) - the same generic, display-only normalization
        idiom ChromaVectorIndex._distance_to_score uses for its raw distance
        value. This is a coarse, best-effort number, not a calibrated
        probability.

        The score plugged in here is BM25Reranker's own second-pass score
        (see bm25_reranker.py), which can be negative for a genuinely
        relevant chunk when the candidate pool is tiny - its IDF term
        (~ log((N-df+0.5)/(df+0.5))) goes negative once a keyword appears in
        nearly all of a small pool. That's a corpus-size artifact, not
        evidence of irrelevance, and `sufficient_evidence` is already the
        authoritative relevance signal above - so a non-positive score
        floors at a small positive value instead of collapsing confidence to
        the same 0.0 used for "no evidence at all", which would make the two
        cases indistinguishable to a caller."""
        if not generated_answer.sufficient_evidence or not chunks:
            return 0.0

        cited_chunk_ids = {citation.chunk_id for citation in generated_answer.citations}
        scored_chunks = [chunk for chunk in chunks if chunk.chunk_id in cited_chunk_ids] or list(chunks)

        top_score = max(max(chunk.score for chunk in scored_chunks), 0.01)
        return round(top_score / (top_score + 1), 4)
