from agents.study.retrieval.filter_builder import normalize_subjects
from domain.entities.intent import IntentPrediction
from domain.entities.metadata_filter import MetadataFilter
from domain.entities.processed_query import ProcessedQuery
from domain.interfaces.filter_builder import IFilterBuilder


class NullFilterBuilder(IFilterBuilder):
    """IFilterBuilder that skips all query-derived filtering: never scopes by
    content_type, regardless of query or intent. Used when metadata filtering
    is disabled via configuration (retrieval_metadata_filtering_enabled=False)
    - swaps in cleanly wherever a real FilterBuilder would go, since both
    satisfy the same interface AgenticRagRetrieval depends on.

    Explicit `document_ids`/`subjects` scoping is still honored: that setting
    disables the *heuristic* content-type derivation, not the user's own
    choice of which books/subjects to search - silently ignoring a selection
    would return answers from material the user deliberately excluded."""

    def build(
        self,
        processed_query: ProcessedQuery,
        intent_prediction: IntentPrediction,
        document_ids: tuple[str, ...] | None = None,
        subjects: tuple[str, ...] | None = None,
    ) -> MetadataFilter | None:
        scope: dict[str, tuple[str, ...]] = {}
        if document_ids:
            scope["document_id"] = document_ids
        normalized_subjects = normalize_subjects(subjects)
        if normalized_subjects:
            scope["subject"] = normalized_subjects
        if scope:
            return MetadataFilter(is_in=scope)
        return None
