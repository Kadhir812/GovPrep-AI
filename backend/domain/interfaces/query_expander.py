from abc import ABC, abstractmethod

from domain.entities.processed_query import ProcessedQuery


class IQueryExpander(ABC):
    """Swappable-algorithm stage (like IIntentClassifier/IFilterBuilder):
    deterministically derives additional related terms from a
    ProcessedQuery, without ever mutating the query itself."""

    @abstractmethod
    def expand(self, processed_query: ProcessedQuery) -> tuple[str, ...]: ...
