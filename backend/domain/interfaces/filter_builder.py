from abc import ABC, abstractmethod

from domain.entities.intent import IntentPrediction
from domain.entities.metadata_filter import MetadataFilter
from domain.entities.processed_query import ProcessedQuery


class IFilterBuilder(ABC):
    """Swappable-algorithm stage (like IIntentClassifier) that decides
    whether - and how - a retrieval call should be scoped by metadata,
    without any caller ever constructing a MetadataFilter by hand.

    `document_ids` and `subjects` are explicit caller-supplied scoping (the
    user picked which books/subjects to search) rather than anything derived
    from the query, so they arrive as arguments instead of being detected
    here - every implementation must honor them, including ones that skip
    derived filtering entirely (see NullFilterBuilder)."""

    @abstractmethod
    def build(
        self,
        processed_query: ProcessedQuery,
        intent_prediction: IntentPrediction,
        document_ids: tuple[str, ...] | None = None,
        subjects: tuple[str, ...] | None = None,
    ) -> MetadataFilter | None: ...
