from agents.study.retrieval.null_filter_builder import NullFilterBuilder
from domain.entities.intent import Intent, IntentPrediction
from domain.entities.metadata_filter import MetadataFilter
from domain.entities.processed_query import ProcessedQuery


def _query(text: str) -> ProcessedQuery:
    return ProcessedQuery(original_query=text, normalized_query=text.lower(), keywords=tuple(text.lower().split()))


def test_always_returns_none_regardless_of_query_or_intent():
    builder = NullFilterBuilder()

    result = builder.build(_query("Elements of State"), IntentPrediction(intent=Intent.EXPLAIN, confidence=1.0))

    assert result is None


def test_returns_none_even_for_glossary_or_exercise_style_queries():
    """A real FilterBuilder would return a content_type filter for these -
    NullFilterBuilder must not, since it's the deliberate "filtering fully
    disabled" no-op."""
    builder = NullFilterBuilder()

    assert builder.build(_query("define secularism"), IntentPrediction(intent=Intent.EXPLAIN, confidence=1.0)) is None
    assert builder.build(_query("mcqs on the state"), IntentPrediction(intent=Intent.EXPLAIN, confidence=0.0)) is None


def test_returns_none_for_zero_confidence_fallback_too():
    builder = NullFilterBuilder()

    result = builder.build(_query("asdkj qwoeiuqw"), IntentPrediction(intent=Intent.EXPLAIN, confidence=0.0))

    assert result is None


def test_explicit_document_scope_is_still_honored():
    """Disabling metadata filtering turns off the *derived* content-type
    heuristic, not the user's own choice of which books to search - a book
    selection silently ignored would answer from excluded books."""
    builder = NullFilterBuilder()

    result = builder.build(
        _query("define secularism"),
        IntentPrediction(intent=Intent.EXPLAIN, confidence=1.0),
        document_ids=("doc-a", "doc-b"),
    )

    assert result == MetadataFilter(is_in={"document_id": ("doc-a", "doc-b")})
    # and still no content_type constraint sneaks in
    assert result.equals == {}


def test_explicit_subject_scope_is_still_honored():
    builder = NullFilterBuilder()

    result = builder.build(
        _query("define secularism"),
        IntentPrediction(intent=Intent.EXPLAIN, confidence=1.0),
        document_ids=("doc-a",),
        subjects=("History",),
    )

    assert result == MetadataFilter(is_in={"document_id": ("doc-a",), "subject": ("history",)})
    assert result.equals == {}
