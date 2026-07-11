from abc import ABC, abstractmethod

from domain.entities.metadata_filter import MetadataFilter
from domain.entities.processed_query import ProcessedQuery
from domain.entities.scored_chunk import ScoredChunk


class IRetriever(ABC):
    @abstractmethod
    def retrieve(
        self,
        processed_query: ProcessedQuery,
        query_embedding: list[float],
        top_k: int,
        metadata_filter: MetadataFilter | None = None,
    ) -> list[ScoredChunk]: ...
