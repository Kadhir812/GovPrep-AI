from abc import ABC, abstractmethod

from domain.entities.metadata_filter import MetadataFilter
from domain.entities.processed_query import ProcessedQuery
from domain.entities.rag_retrieval_result import RagRetrievalResult


class IRagRetrievalPipeline(ABC):
    @abstractmethod
    async def retrieve(
        self, processed_query: ProcessedQuery, metadata_filter: MetadataFilter | None = None
    ) -> RagRetrievalResult: ...
