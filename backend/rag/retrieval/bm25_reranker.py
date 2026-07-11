import logging

from rank_bm25 import BM25Okapi

from domain.entities.processed_query import ProcessedQuery
from domain.entities.scored_chunk import ScoredChunk
from domain.interfaces.reranker import IReranker
from rag.retrieval.tokenizer import tokenize

DEFAULT_TOP_K = 5

logger = logging.getLogger(__name__)


class BM25Reranker(IReranker):
    """Non-LLM reranker: re-scores the given candidate chunks with a fresh
    BM25 pass scoped only to those candidates, not the whole corpus. This is
    a genuine second opinion rather than a restatement of the score the
    candidates already carry - IDF here is computed only over this small
    candidate set, so a term that's common across the whole book but rare
    among these specific candidates gets weighted differently than it did
    during initial retrieval (see hybrid-retrieval.md).

    IReranker is the swap point for a future reranker (e.g. a cross-encoder
    or LLM-based one): any replacement just implements rerank() with the same
    signature - nothing that calls a reranker needs to change."""

    def rerank(self, query: ProcessedQuery, chunks: list[ScoredChunk], top_k: int = DEFAULT_TOP_K) -> list[ScoredChunk]:
        if top_k <= 0 or not chunks:
            return []

        keywords = list(query.keywords)
        if not keywords:
            return chunks[:top_k]

        tokenized_chunks = [tokenize(chunk.text) for chunk in chunks]
        bm25 = BM25Okapi(tokenized_chunks)
        scores = bm25.get_scores(keywords)

        # A chunk qualifies if it actually shares a keyword with the query -
        # not "BM25's combined score is positive". BM25Okapi's IDF term can go
        # negative once a keyword appears in most/all of a *small* candidate
        # pool (e.g. a single-chunk pool where that chunk contains the exact
        # keyword still scores negative, since IDF ~ log((N-df+0.5)/(df+0.5))
        # with N=df=1), which would wrongly drop the one genuinely relevant
        # chunk. Keyword overlap is the actual relevance signal; the BM25
        # score is still used below, but only to rank the overlapping
        # candidates against each other, not to gate them.
        keyword_set = set(keywords)
        rescored = [
            ScoredChunk(chunk_id=chunk.chunk_id, text=chunk.text, metadata=chunk.metadata, score=float(score))
            for chunk, tokens, score in zip(chunks, tokenized_chunks, scores)
            if keyword_set.intersection(tokens)
        ]

        if not rescored:
            # BM25 has nothing to rank here - every candidate has zero lexical
            # overlap with the query (e.g. a vector-only match, see
            # hybrid-retrieval.md's "zero shared keywords" example), not "all
            # candidates are irrelevant". Discarding them would silently turn
            # a real, semantically-relevant HybridRetriever result into "no
            # answer" downstream. Falling back to the incoming (fused, and
            # since last change, structurally-boosted) HybridRetriever order
            # means this reranker can only ever improve or preserve ranking,
            # never erase it.
            logger.debug(
                "bm25_reranker no keyword overlap across %d candidate(s); falling back to incoming order",
                len(chunks),
            )
            return chunks[:top_k]

        rescored.sort(key=lambda scored_chunk: scored_chunk.score, reverse=True)
        return rescored[:top_k]
