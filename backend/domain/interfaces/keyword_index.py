from abc import ABC, abstractmethod

from domain.entities.metadata_filter import MetadataFilter
from domain.entities.scored_chunk import ScoredChunk


class IKeywordIndex(ABC):
    @abstractmethod
    def search(
        self, keywords: list[str], top_k: int, metadata_filter: MetadataFilter | None = None
    ) -> list[ScoredChunk]: ...
