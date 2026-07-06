from abc import ABC, abstractmethod

from domain.entities.processed_query import ProcessedQuery
from domain.entities.scored_chunk import ScoredChunk


class IReranker(ABC):
    @abstractmethod
    def rerank(self, query: ProcessedQuery, chunks: list[ScoredChunk], top_k: int = 5) -> list[ScoredChunk]: ...
