from abc import ABC, abstractmethod

from domain.entities.processed_query import ProcessedQuery


class IQueryProcessor(ABC):
    @abstractmethod
    def process(self, query: str) -> ProcessedQuery: ...
