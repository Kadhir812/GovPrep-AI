import re

from agents.study.retrieval.content_type_keywords import DEFAULT_EXERCISE_KEYWORDS, DEFAULT_GLOSSARY_KEYWORDS
from domain.entities.intent import IntentPrediction
from domain.entities.metadata_filter import MetadataFilter
from domain.entities.processed_query import ProcessedQuery
from domain.interfaces.filter_builder import IFilterBuilder

_CONCEPT_CONTENT_TYPE = "concept"
# Public (not "_"-prefixed): AgenticRagRetrieval needs to recognize when a
# MetadataFilter it received back is specifically the glossary one, to decide
# whether its glossary-empty fallback retry applies - see agentic_rag.py.
GLOSSARY_CONTENT_TYPE = "glossary"
_EXERCISE_CONTENT_TYPE = "exercise"
# Dedicated table chunks (rag/chunking/table_chunk_builder.py) are conceptual
# content in table form - the intent-driven "concept" branch must admit them,
# or a filter meant to exclude exercises/glossary would silently hide every
# table from ordinary questions.
_TABLE_CONTENT_TYPE = "table"


def _compile_keyword_pattern(keywords: tuple[str, ...]) -> re.Pattern[str] | None:
    if not keywords:
        return None
    return re.compile(r"\b(" + "|".join(re.escape(keyword) for keyword in keywords) + r")\b", re.IGNORECASE)


def normalize_subjects(subjects: tuple[str, ...] | None) -> tuple[str, ...]:
    """Lowercase/whitespace-normalize caller-supplied subject values to the
    form ingestion stores in chunk metadata (subject_rules.py stores
    lowercase); drops values that are empty after normalization."""
    if not subjects:
        return ()
    normalized = (" ".join(subject.lower().split()) for subject in subjects)
    return tuple(subject for subject in normalized if subject)


def _explicit_scope(
    document_ids: tuple[str, ...] | None, subjects: tuple[str, ...] | None
) -> dict[str, tuple[str, ...]]:
    scope: dict[str, tuple[str, ...]] = {}
    if document_ids:
        scope["document_id"] = document_ids
    normalized_subjects = normalize_subjects(subjects)
    if normalized_subjects:
        scope["subject"] = normalized_subjects
    return scope


class FilterBuilder(IFilterBuilder):
    """Deterministic, rule-based construction of MetadataFilter instances
    from a ProcessedQuery + IntentPrediction - no LLM, no retrieval. The
    single place in the codebase allowed to construct a MetadataFilter;
    every caller (AgenticRagRetrieval today, any future retrieval entry
    point) goes through build() instead.

    Content-type routing is checked most-specific-first: Glossary and
    Exercise triggers are matched against the query text directly (a
    question can be phrased as an "explain"-style ask while still targeting
    glossary or exercise content), falling through to the intent-driven
    "concept" default only when neither applies. Matching against
    `normalized_query` rather than `ProcessedQuery.keywords` is deliberate -
    the keyword extractor deliberately strips instructional verbs like
    "define"/"explain"/"describe" as stopwords (see
    rag/query_processing/keyword_extractor.py), which would silently break
    glossary detection if it read from `keywords` instead.

    Query-derived future filters (unit, section) are additional entries in
    the same MetadataFilter.equals dict this class already builds - adding
    that logic here never changes build()'s signature. Explicit
    caller-supplied scoping is different: `document_ids` (the user's
    selected books) and `subjects` (the user's selected subjects) can't be
    derived from the query, so they arrive as arguments and are merged into
    every branch's result as MetadataFilter.is_in entries (OR within each
    key, AND across keys and with whatever content_type constraint the
    query itself earned). Subject values are normalized to the lowercase
    form ingestion stores (see subject_rules.py) so a caller sending
    "History" still matches."""

    def __init__(
        self,
        glossary_keywords: tuple[str, ...] = DEFAULT_GLOSSARY_KEYWORDS,
        exercise_keywords: tuple[str, ...] = DEFAULT_EXERCISE_KEYWORDS,
    ) -> None:
        self._glossary_pattern = _compile_keyword_pattern(glossary_keywords)
        self._exercise_pattern = _compile_keyword_pattern(exercise_keywords)

    def build(
        self,
        processed_query: ProcessedQuery,
        intent_prediction: IntentPrediction,
        document_ids: tuple[str, ...] | None = None,
        subjects: tuple[str, ...] | None = None,
    ) -> MetadataFilter | None:
        query_text = processed_query.normalized_query
        explicit_scope = _explicit_scope(document_ids, subjects)

        if self._glossary_pattern is not None and self._glossary_pattern.search(query_text):
            return MetadataFilter(equals={"content_type": GLOSSARY_CONTENT_TYPE}, is_in=explicit_scope)

        if self._exercise_pattern is not None and self._exercise_pattern.search(query_text):
            return MetadataFilter(equals={"content_type": _EXERCISE_CONTENT_TYPE}, is_in=explicit_scope)

        if intent_prediction.confidence <= 0.0:
            # No lexical evidence for any intent at all (the classifier's
            # gibberish/unrecognized-question fallback) - we genuinely don't
            # know what this query is asking for, so don't narrow retrieval
            # to "concept" and risk hiding a valid glossary/exercise answer.
            # The user's explicit book/subject selection still applies, though.
            return MetadataFilter(is_in=explicit_scope) if explicit_scope else None

        # Every remaining intent (EXPLAIN, COMPARE, EXAMPLE, SUMMARIZE, and
        # the study-mode intents SIMPLIFY/KEY_POINTS/SHORT_NOTES/
        # REVISION_NOTES - see domain/entities/intent.py) maps to the same
        # conceptual bucket - one shared branch, not a per-intent switch,
        # because content_type routing is a query-content question
        # ("does this ask for a definition, an exercise, ...?"), while a
        # study mode only changes the answer's phrasing/shape, never what
        # kind of chunk it should be grounded in. Expressed as is_in so
        # table chunks participate exactly like paragraph (concept) chunks;
        # glossary/exercise stay excluded.
        return MetadataFilter(
            is_in={"content_type": (_CONCEPT_CONTENT_TYPE, _TABLE_CONTENT_TYPE), **explicit_scope}
        )
