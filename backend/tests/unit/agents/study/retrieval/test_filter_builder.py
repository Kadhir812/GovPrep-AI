import pytest

from agents.study.retrieval.filter_builder import FilterBuilder
from domain.entities.intent import Intent, IntentPrediction
from domain.entities.metadata_filter import MetadataFilter
from domain.entities.processed_query import ProcessedQuery


def _query(normalized_query: str, keywords: tuple[str, ...] = ()) -> ProcessedQuery:
    return ProcessedQuery(original_query=normalized_query, normalized_query=normalized_query, keywords=keywords)


def _prediction(intent: Intent, confidence: float) -> IntentPrediction:
    return IntentPrediction(intent=intent, confidence=confidence)


class TestIntentMappedToConcept:
    """Requirement 4: every intent (with real matched evidence) maps to
    content_type=concept/table when no glossary/exercise signal is present -
    including the Phase 2 Module 1 study-mode intents (Simplify/Key Points/
    Short Notes/Revision Notes). This is the retrieval-preservation proof:
    a study mode only changes prompt phrasing (see templates.py), never
    which chunks get retrieved - parametrizing over every Intent member
    (not just the original four) is what actually proves that."""

    @pytest.mark.parametrize("intent", list(Intent))
    def test_maps_to_concept(self, intent: Intent):
        builder = FilterBuilder()
        query = _query("what are fundamental rights")

        result = builder.build(query, _prediction(intent, confidence=1.0))

        assert result == MetadataFilter(is_in={"content_type": ("concept", "table")})

    def test_every_study_mode_produces_the_identical_filter_as_explain(self):
        """Explicit side-by-side proof, not just "same shape" - the actual
        MetadataFilter object every study mode builds is byte-identical to
        what EXPLAIN builds for the same query, for every book/subject
        scoping combination."""
        builder = FilterBuilder()
        query = _query("what are fundamental rights")
        baseline = builder.build(query, _prediction(Intent.EXPLAIN, confidence=1.0))

        for intent in (Intent.SIMPLIFY, Intent.KEY_POINTS, Intent.SHORT_NOTES, Intent.REVISION_NOTES):
            assert builder.build(query, _prediction(intent, confidence=1.0)) == baseline

        scoped_baseline = builder.build(
            query, _prediction(Intent.EXPLAIN, confidence=1.0), document_ids=("doc-a",), subjects=("history",)
        )
        for intent in (Intent.SIMPLIFY, Intent.KEY_POINTS, Intent.SHORT_NOTES, Intent.REVISION_NOTES):
            scoped = builder.build(
                query, _prediction(intent, confidence=1.0), document_ids=("doc-a",), subjects=("history",)
            )
            assert scoped == scoped_baseline


class TestGlossaryDetection:
    def test_glossary_keyword_routes_to_glossary_content_type(self):
        builder = FilterBuilder()
        query = _query("what is the glossary meaning of secularism")

        result = builder.build(query, _prediction(Intent.EXPLAIN, confidence=1.0))

        assert result == MetadataFilter(equals={"content_type": "glossary"})

    def test_define_keyword_routes_to_glossary_even_though_stopword_stripped_from_keywords(self):
        """`extract_keywords` deliberately drops "define" as an instructional
        stopword (see keyword_extractor.py), so FilterBuilder must read
        `normalized_query`, not `ProcessedQuery.keywords`, or this signal
        would silently disappear."""
        builder = FilterBuilder()
        query = _query("define federalism", keywords=("federalism",))  # "define" absent from keywords, by design

        result = builder.build(query, _prediction(Intent.EXPLAIN, confidence=1.0))

        assert result == MetadataFilter(equals={"content_type": "glossary"})

    def test_glossary_detection_wins_over_intent_based_concept_default(self):
        builder = FilterBuilder()
        query = _query("what is the definition of liberalism")

        result = builder.build(query, _prediction(Intent.EXPLAIN, confidence=1.0))

        assert result == MetadataFilter(equals={"content_type": "glossary"})

    def test_glossary_detection_applies_regardless_of_intent(self):
        builder = FilterBuilder()
        query = _query("compare the definition of liberalism and conservatism")

        result = builder.build(query, _prediction(Intent.COMPARE, confidence=1.0))

        assert result == MetadataFilter(equals={"content_type": "glossary"})


class TestExerciseDetection:
    def test_mcq_keyword_routes_to_exercise_content_type(self):
        builder = FilterBuilder()
        query = _query("give me some mcqs on the election commission")

        result = builder.build(query, _prediction(Intent.EXPLAIN, confidence=0.0))

        assert result == MetadataFilter(equals={"content_type": "exercise"})

    def test_practice_question_phrase_routes_to_exercise_content_type(self):
        builder = FilterBuilder()
        query = _query("practice questions for unit 5")

        result = builder.build(query, _prediction(Intent.EXPLAIN, confidence=0.0))

        assert result == MetadataFilter(equals={"content_type": "exercise"})

    def test_glossary_takes_priority_when_both_glossary_and_exercise_keywords_present(self):
        builder = FilterBuilder()
        query = _query("define the term used in this exercise")

        result = builder.build(query, _prediction(Intent.EXPLAIN, confidence=1.0))

        assert result == MetadataFilter(equals={"content_type": "glossary"})


class TestNoFilterFallback:
    """Requirement 6: return None when no filtering should be applied."""

    def test_zero_confidence_fallback_with_no_content_signal_returns_none(self):
        builder = FilterBuilder()
        query = _query("asdkj qwoeiuqw random gibberish")

        result = builder.build(query, _prediction(Intent.EXPLAIN, confidence=0.0))

        assert result is None

    def test_glossary_or_exercise_signal_overrides_zero_confidence_fallback(self):
        """Even with zero intent-classification confidence, an explicit
        glossary/exercise keyword is still a real signal and should not be
        discarded just because intent detection itself found nothing."""
        builder = FilterBuilder()
        query = _query("glossary")

        result = builder.build(query, _prediction(Intent.EXPLAIN, confidence=0.0))

        assert result == MetadataFilter(equals={"content_type": "glossary"})


class TestCaseInsensitivity:
    def test_matching_is_case_insensitive(self):
        builder = FilterBuilder()
        query = _query("GIVE ME THE GLOSSARY DEFINITION")

        result = builder.build(query, _prediction(Intent.EXPLAIN, confidence=1.0))

        assert result == MetadataFilter(equals={"content_type": "glossary"})


class TestDocumentScope:
    """Explicit book selection: `document_ids` becomes an is_in entry on
    every branch's result, ANDed with whatever content_type the query
    earned - including the zero-confidence branch that otherwise returns
    None."""

    _DOCS = ("doc-a", "doc-b")

    def test_document_scope_is_added_to_concept_filter(self):
        builder = FilterBuilder()
        query = _query("what are fundamental rights")

        result = builder.build(query, _prediction(Intent.EXPLAIN, confidence=1.0), document_ids=self._DOCS)

        assert result == MetadataFilter(is_in={"content_type": ("concept", "table"), "document_id": self._DOCS})

    def test_document_scope_is_added_to_glossary_filter(self):
        builder = FilterBuilder()
        query = _query("define federalism")

        result = builder.build(query, _prediction(Intent.EXPLAIN, confidence=1.0), document_ids=self._DOCS)

        assert result == MetadataFilter(equals={"content_type": "glossary"}, is_in={"document_id": self._DOCS})

    def test_document_scope_is_added_to_exercise_filter(self):
        builder = FilterBuilder()
        query = _query("practice questions for unit 5")

        result = builder.build(query, _prediction(Intent.EXPLAIN, confidence=0.0), document_ids=self._DOCS)

        assert result == MetadataFilter(equals={"content_type": "exercise"}, is_in={"document_id": self._DOCS})

    def test_zero_confidence_fallback_still_applies_document_scope(self):
        """No content-type signal means no content_type constraint - but the
        user's explicit book selection is not a heuristic and must never be
        dropped with it."""
        builder = FilterBuilder()
        query = _query("asdkj qwoeiuqw random gibberish")

        result = builder.build(query, _prediction(Intent.EXPLAIN, confidence=0.0), document_ids=self._DOCS)

        assert result == MetadataFilter(is_in={"document_id": self._DOCS})

    def test_empty_document_ids_behaves_like_none(self):
        builder = FilterBuilder()
        query = _query("what are fundamental rights")

        result = builder.build(query, _prediction(Intent.EXPLAIN, confidence=1.0), document_ids=())

        assert result == MetadataFilter(is_in={"content_type": ("concept", "table")})


class TestSubjectScope:
    """Explicit subject selection: `subjects` becomes an is_in entry ANDed
    with content_type and document scope, normalized to the lowercase form
    ingestion stores (subject_rules.py)."""

    def test_subject_scope_is_added_to_concept_filter(self):
        builder = FilterBuilder()
        query = _query("what are fundamental rights")

        result = builder.build(query, _prediction(Intent.EXPLAIN, confidence=1.0), subjects=("history", "civics"))

        assert result == MetadataFilter(
            is_in={"content_type": ("concept", "table"), "subject": ("history", "civics")}
        )

    def test_subject_values_are_normalized_to_stored_form(self):
        builder = FilterBuilder()
        query = _query("what are fundamental rights")

        result = builder.build(
            query, _prediction(Intent.EXPLAIN, confidence=1.0), subjects=("History", "  Political   Science ")
        )

        assert result == MetadataFilter(
            is_in={"content_type": ("concept", "table"), "subject": ("history", "political science")}
        )

    def test_subjects_and_document_ids_combine(self):
        builder = FilterBuilder()
        query = _query("define federalism")

        result = builder.build(
            query,
            _prediction(Intent.EXPLAIN, confidence=1.0),
            document_ids=("doc-a",),
            subjects=("civics",),
        )

        assert result == MetadataFilter(
            equals={"content_type": "glossary"},
            is_in={"document_id": ("doc-a",), "subject": ("civics",)},
        )

    def test_zero_confidence_fallback_still_applies_subject_scope(self):
        builder = FilterBuilder()
        query = _query("asdkj qwoeiuqw random gibberish")

        result = builder.build(query, _prediction(Intent.EXPLAIN, confidence=0.0), subjects=("economics",))

        assert result == MetadataFilter(is_in={"subject": ("economics",)})

    def test_empty_or_blank_subjects_behave_like_none(self):
        builder = FilterBuilder()
        query = _query("what are fundamental rights")

        result = builder.build(query, _prediction(Intent.EXPLAIN, confidence=1.0), subjects=("", "   "))

        assert result == MetadataFilter(is_in={"content_type": ("concept", "table")})


class TestCustomKeywordInjection:
    """Keyword lists are constructor-injectable, the same pluggable-default
    pattern as DEFAULT_INTENT_RULES / DEFAULT_ABBREVIATIONS elsewhere in this
    codebase."""

    def test_custom_glossary_keywords_override_defaults(self):
        builder = FilterBuilder(glossary_keywords=("dictionary",), exercise_keywords=())
        query = _query("what does the dictionary say about secularism")

        result = builder.build(query, _prediction(Intent.EXPLAIN, confidence=1.0))

        assert result == MetadataFilter(equals={"content_type": "glossary"})

    def test_empty_keyword_tuples_disable_that_category(self):
        builder = FilterBuilder(glossary_keywords=(), exercise_keywords=())
        query = _query("define federalism")

        result = builder.build(query, _prediction(Intent.EXPLAIN, confidence=1.0))

        # "define" would normally trigger glossary; with glossary detection
        # disabled it falls through to the intent-based concept default.
        assert result == MetadataFilter(is_in={"content_type": ("concept", "table")})
