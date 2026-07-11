from rank_bm25 import BM25Okapi

from domain.entities.indexed_chunk import IndexedChunk
from domain.entities.metadata_filter import MetadataFilter
from domain.entities.scored_chunk import ScoredChunk
from domain.interfaces.keyword_index import IKeywordIndex
from rag.retrieval.tokenizer import tokenize


class BM25Index(IKeywordIndex):
    """Okapi BM25 (via rank_bm25) over an in-memory corpus snapshot passed at
    construction. Rebuilt fresh each time one is created - there is no
    persistence or incremental-update story here, matching how every other
    per-request collaborator in this codebase is freshly constructed rather
    than cached (see ingestion-pipeline.md)."""

    def __init__(self, corpus: list[IndexedChunk]) -> None:
        self._chunks = corpus
        self._bm25 = BM25Okapi([tokenize(chunk.text) for chunk in corpus]) if corpus else None

    def search(
        self, keywords: list[str], top_k: int, metadata_filter: MetadataFilter | None = None
    ) -> list[ScoredChunk]:
        if top_k <= 0 or not keywords or self._bm25 is None:
            return []

        scores = self._bm25.get_scores(keywords)
        ranked_indices = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)

        results: list[ScoredChunk] = []
        for index in ranked_indices:
            if len(results) >= top_k:
                break
            score = float(scores[index])
            if score <= 0:
                break
            chunk = self._chunks[index]
            if metadata_filter is not None and not metadata_filter.matches(chunk.metadata):
                continue
            results.append(ScoredChunk(chunk_id=chunk.id, text=chunk.text, metadata=dict(chunk.metadata), score=score))
        return results
