from abc import ABC, abstractmethod

from domain.entities.scored_chunk import ScoredChunk


class IKeywordIndex(ABC):
    @abstractmethod
    def search(self, keywords: list[str], top_k: int) -> list[ScoredChunk]: ...
