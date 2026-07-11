from agents.study.retrieval.agentic_rag import AgenticRagRetrieval
from domain.entities.intent import Intent, IntentPrediction
from domain.entities.metadata_filter import MetadataFilter
from domain.entities.processed_query import ProcessedQuery
from domain.entities.rag_retrieval_result import RagRetrievalResult
from domain.entities.scored_chunk import ScoredChunk
from domain.interfaces.filter_builder import IFilterBuilder
from domain.interfaces.rag_retrieval_pipeline import IRagRetrievalPipeline


class _FakeFilterBuilder(IFilterBuilder):
    def __init__(self, filter_to_return: MetadataFilter | None) -> None:
        self._filter_to_return = filter_to_return
        self.received_args: tuple[ProcessedQuery, IntentPrediction] | None = None
        self.received_document_ids: tuple[str, ...] | None = None
        self.received_subjects: tuple[str, ...] | None = None

    def build(
        self,
        processed_query: ProcessedQuery,
        intent_prediction: IntentPrediction,
        document_ids: tuple[str, ...] | None = None,
        subjects: tuple[str, ...] | None = None,
    ) -> MetadataFilter | None:
        self.received_args = (processed_query, intent_prediction)
        self.received_document_ids = document_ids
        self.received_subjects = subjects
        return self._filter_to_return


class _FakeRagRetrievalPipeline(IRagRetrievalPipeline):
    def __init__(self) -> None:
        self.received_filter: MetadataFilter | None = "unset"  # type: ignore[assignment]

    async def retrieve(self, processed_query: ProcessedQuery, metadata_filter=None) -> RagRetrievalResult:
        self.received_filter = metadata_filter
        return RagRetrievalResult(retrieved_chunks=(), citations=())


def _query() -> ProcessedQuery:
    return ProcessedQuery(original_query="q", normalized_query="q", keywords=("q",))


def _prediction() -> IntentPrediction:
    return IntentPrediction(intent=Intent.EXPLAIN, confidence=1.0)


async def test_uses_filter_builder_output_for_retrieval():
    metadata_filter = MetadataFilter(equals={"content_type": "concept"})
    filter_builder = _FakeFilterBuilder(filter_to_return=metadata_filter)
    rag_pipeline = _FakeRagRetrievalPipeline()
    agentic_rag = AgenticRagRetrieval(rag_pipeline=rag_pipeline, filter_builder=filter_builder)

    await agentic_rag.run(_query(), _prediction())

    assert rag_pipeline.received_filter is metadata_filter


async def test_passes_processed_query_and_intent_prediction_to_filter_builder():
    filter_builder = _FakeFilterBuilder(filter_to_return=None)
    rag_pipeline = _FakeRagRetrievalPipeline()
    agentic_rag = AgenticRagRetrieval(rag_pipeline=rag_pipeline, filter_builder=filter_builder)
    query = _query()
    prediction = _prediction()

    await agentic_rag.run(query, prediction)

    assert filter_builder.received_args == (query, prediction)


async def test_none_filter_from_builder_is_forwarded_unchanged():
    filter_builder = _FakeFilterBuilder(filter_to_return=None)
    rag_pipeline = _FakeRagRetrievalPipeline()
    agentic_rag = AgenticRagRetrieval(rag_pipeline=rag_pipeline, filter_builder=filter_builder)

    await agentic_rag.run(_query(), _prediction())

    assert rag_pipeline.received_filter is None


async def test_never_constructs_metadata_filter_itself():
    """AgenticRagRetrieval must delegate every filter decision to
    IFilterBuilder - whatever it returns (even a filter the retrieval
    pipeline receiving class didn't ask for) passes through untouched,
    proving AgenticRagRetrieval never builds or mutates its own
    MetadataFilter."""
    sentinel_filter = MetadataFilter(equals={"unit": "unit_9"})
    filter_builder = _FakeFilterBuilder(filter_to_return=sentinel_filter)
    rag_pipeline = _FakeRagRetrievalPipeline()
    agentic_rag = AgenticRagRetrieval(rag_pipeline=rag_pipeline, filter_builder=filter_builder)

    await agentic_rag.run(_query(), _prediction())

    assert rag_pipeline.received_filter is sentinel_filter


# --- Glossary fallback retry (agentic_rag.py's run() docstring/comment) ---


def _chunk(chunk_id: str = "c1") -> ScoredChunk:
    return ScoredChunk(chunk_id=chunk_id, text="text", metadata={}, score=1.0)


class _RecordingRagRetrievalPipeline(IRagRetrievalPipeline):
    """Returns a different canned result depending on whether it was called
    with a metadata_filter or not, and records every call's filter argument -
    so a test can assert both *what* came back and *how many times* (and
    with what filter) retrieve() was actually invoked."""

    def __init__(self, filtered_result: RagRetrievalResult, unfiltered_result: RagRetrievalResult) -> None:
        self._filtered_result = filtered_result
        self._unfiltered_result = unfiltered_result
        self.calls: list[MetadataFilter | None] = []

    async def retrieve(
        self, processed_query: ProcessedQuery, metadata_filter: MetadataFilter | None = None
    ) -> RagRetrievalResult:
        self.calls.append(metadata_filter)
        return self._unfiltered_result if metadata_filter is None else self._filtered_result


_GLOSSARY_FILTER = MetadataFilter(equals={"content_type": "glossary"})


async def test_glossary_hit_does_not_trigger_fallback():
    """'Define Liberty': the glossary filter already finds a real glossary
    entry, so there must be no second (unfiltered) retrieval call at all."""
    filter_builder = _FakeFilterBuilder(filter_to_return=_GLOSSARY_FILTER)
    rag_pipeline = _RecordingRagRetrievalPipeline(
        filtered_result=RagRetrievalResult(retrieved_chunks=(_chunk("liberty-glossary"),), citations=()),
        unfiltered_result=RagRetrievalResult(retrieved_chunks=(_chunk("unexpected"),), citations=()),
    )
    agentic_rag = AgenticRagRetrieval(rag_pipeline=rag_pipeline, filter_builder=filter_builder)

    result = await agentic_rag.run(_query(), _prediction())

    assert rag_pipeline.calls == [_GLOSSARY_FILTER]  # exactly one call, still filtered
    assert [chunk.chunk_id for chunk in result.retrieved_chunks] == ["liberty-glossary"]


async def test_glossary_miss_falls_back_to_unfiltered_retrieval():
    """'Define Public Opinion': glossary-scoped retrieval finds nothing (the
    term is defined in body prose, not the Glossary), so the fallback must
    retry once, unfiltered, and the body-text chunk it finds must win."""
    filter_builder = _FakeFilterBuilder(filter_to_return=_GLOSSARY_FILTER)
    rag_pipeline = _RecordingRagRetrievalPipeline(
        filtered_result=RagRetrievalResult(retrieved_chunks=(), citations=()),
        unfiltered_result=RagRetrievalResult(retrieved_chunks=(_chunk("section-10-2-hindrances"),), citations=()),
    )
    agentic_rag = AgenticRagRetrieval(rag_pipeline=rag_pipeline, filter_builder=filter_builder)

    result = await agentic_rag.run(_query(), _prediction())

    assert rag_pipeline.calls == [_GLOSSARY_FILTER, None]  # glossary attempt, then one unfiltered retry
    assert [chunk.chunk_id for chunk in result.retrieved_chunks] == ["section-10-2-hindrances"]


async def test_unknown_term_fails_both_attempts_without_a_third_retry():
    """'Define XYZXYZ': neither the glossary-scoped nor the unfiltered retry
    finds anything real - the caller gets an honest empty result, and
    retrieve() is called exactly twice, never more (no infinite loop)."""
    filter_builder = _FakeFilterBuilder(filter_to_return=_GLOSSARY_FILTER)
    rag_pipeline = _RecordingRagRetrievalPipeline(
        filtered_result=RagRetrievalResult(retrieved_chunks=(), citations=()),
        unfiltered_result=RagRetrievalResult(retrieved_chunks=(), citations=()),
    )
    agentic_rag = AgenticRagRetrieval(rag_pipeline=rag_pipeline, filter_builder=filter_builder)

    result = await agentic_rag.run(_query(), _prediction())

    assert rag_pipeline.calls == [_GLOSSARY_FILTER, None]
    assert result.retrieved_chunks == ()


async def test_non_glossary_filter_never_triggers_fallback_even_with_zero_results():
    """A "concept"-filtered (ordinary, non-definition) query finding nothing
    must behave exactly as before this change - no retry, no second call -
    proving the fallback is scoped to the glossary filter specifically."""
    concept_filter = MetadataFilter(equals={"content_type": "concept"})
    filter_builder = _FakeFilterBuilder(filter_to_return=concept_filter)
    rag_pipeline = _RecordingRagRetrievalPipeline(
        filtered_result=RagRetrievalResult(retrieved_chunks=(), citations=()),
        unfiltered_result=RagRetrievalResult(retrieved_chunks=(_chunk("would-be-fallback"),), citations=()),
    )
    agentic_rag = AgenticRagRetrieval(rag_pipeline=rag_pipeline, filter_builder=filter_builder)

    result = await agentic_rag.run(_query(), _prediction())

    assert rag_pipeline.calls == [concept_filter]  # exactly one call, no fallback
    assert result.retrieved_chunks == ()


async def test_none_filter_never_triggers_fallback():
    """No filter at all (e.g. the classifier's zero-confidence fallback) is
    not a glossary filter either - must behave exactly as before this
    change."""
    filter_builder = _FakeFilterBuilder(filter_to_return=None)
    rag_pipeline = _RecordingRagRetrievalPipeline(
        filtered_result=RagRetrievalResult(retrieved_chunks=(_chunk("irrelevant"),), citations=()),
        unfiltered_result=RagRetrievalResult(retrieved_chunks=(), citations=()),
    )
    agentic_rag = AgenticRagRetrieval(rag_pipeline=rag_pipeline, filter_builder=filter_builder)

    await agentic_rag.run(_query(), _prediction())

    assert rag_pipeline.calls == [None]  # exactly one call


async def test_document_ids_are_forwarded_to_filter_builder():
    """Explicit book scoping is the caller's input, so AgenticRagRetrieval
    must hand it to IFilterBuilder untouched - it never turns document ids
    into a MetadataFilter itself."""
    filter_builder = _FakeFilterBuilder(filter_to_return=None)
    rag_pipeline = _FakeRagRetrievalPipeline()
    agentic_rag = AgenticRagRetrieval(rag_pipeline=rag_pipeline, filter_builder=filter_builder)

    await agentic_rag.run(_query(), _prediction(), document_ids=("doc-a", "doc-b"))

    assert filter_builder.received_document_ids == ("doc-a", "doc-b")


async def test_omitted_document_ids_reach_filter_builder_as_none():
    filter_builder = _FakeFilterBuilder(filter_to_return=None)
    rag_pipeline = _FakeRagRetrievalPipeline()
    agentic_rag = AgenticRagRetrieval(rag_pipeline=rag_pipeline, filter_builder=filter_builder)

    await agentic_rag.run(_query(), _prediction())

    assert filter_builder.received_document_ids is None


async def test_subjects_are_forwarded_to_filter_builder():
    filter_builder = _FakeFilterBuilder(filter_to_return=None)
    rag_pipeline = _FakeRagRetrievalPipeline()
    agentic_rag = AgenticRagRetrieval(rag_pipeline=rag_pipeline, filter_builder=filter_builder)

    await agentic_rag.run(_query(), _prediction(), subjects=("history", "civics"))

    assert filter_builder.received_subjects == ("history", "civics")


async def test_glossary_fallback_keeps_subject_scope():
    """Same invariant as the book-scope test below, for subjects: the
    glossary-empty retry relaxes only content_type."""
    scoped_glossary_filter = MetadataFilter(
        equals={"content_type": "glossary"}, is_in={"subject": ("history",)}
    )
    filter_builder = _FakeFilterBuilder(filter_to_return=scoped_glossary_filter)
    rag_pipeline = _RecordingRagRetrievalPipeline(
        filtered_result=RagRetrievalResult(retrieved_chunks=(), citations=()),
        unfiltered_result=RagRetrievalResult(retrieved_chunks=(), citations=()),
    )
    agentic_rag = AgenticRagRetrieval(rag_pipeline=rag_pipeline, filter_builder=filter_builder)

    await agentic_rag.run(_query(), _prediction(), subjects=("history",))

    assert rag_pipeline.calls == [
        scoped_glossary_filter,
        MetadataFilter(is_in={"subject": ("history",)}),
    ]


async def test_glossary_fallback_keeps_document_scope():
    """'Define Public Opinion' with two books selected: the glossary-scoped
    attempt finds nothing, and the fallback retry must relax only the
    content_type constraint - the user's book selection survives, or the
    fallback would answer from books the user deliberately excluded."""
    scoped_glossary_filter = MetadataFilter(
        equals={"content_type": "glossary"}, is_in={"document_id": ("doc-a", "doc-b")}
    )
    filter_builder = _FakeFilterBuilder(filter_to_return=scoped_glossary_filter)
    rag_pipeline = _RecordingRagRetrievalPipeline(
        filtered_result=RagRetrievalResult(retrieved_chunks=(), citations=()),
        unfiltered_result=RagRetrievalResult(retrieved_chunks=(), citations=()),
    )
    agentic_rag = AgenticRagRetrieval(rag_pipeline=rag_pipeline, filter_builder=filter_builder)

    await agentic_rag.run(_query(), _prediction(), document_ids=("doc-a", "doc-b"))

    assert rag_pipeline.calls == [
        scoped_glossary_filter,
        MetadataFilter(is_in={"document_id": ("doc-a", "doc-b")}),  # content_type gone, book scope kept
    ]


async def test_min_useful_chunks_is_configurable():
    """A caller that considers a single glossary chunk insufficient can raise
    the bar via the constructor - still capped at exactly one retry."""
    filter_builder = _FakeFilterBuilder(filter_to_return=_GLOSSARY_FILTER)
    rag_pipeline = _RecordingRagRetrievalPipeline(
        filtered_result=RagRetrievalResult(retrieved_chunks=(_chunk("only-one"),), citations=()),
        unfiltered_result=RagRetrievalResult(retrieved_chunks=(_chunk("a"), _chunk("b")), citations=()),
    )
    agentic_rag = AgenticRagRetrieval(rag_pipeline=rag_pipeline, filter_builder=filter_builder, min_useful_chunks=2)

    result = await agentic_rag.run(_query(), _prediction())

    assert rag_pipeline.calls == [_GLOSSARY_FILTER, None]
    assert len(result.retrieved_chunks) == 2
