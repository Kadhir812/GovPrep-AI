from agents.study.retrieval.filter_builder import GLOSSARY_CONTENT_TYPE
from domain.entities.intent import IntentPrediction
from domain.entities.processed_query import ProcessedQuery
from domain.entities.rag_retrieval_result import RagRetrievalResult
from domain.interfaces.filter_builder import IFilterBuilder
from domain.interfaces.rag_retrieval_pipeline import IRagRetrievalPipeline

# Below this many retrieved chunks, a glossary-scoped retrieval is treated as
# having found no usable context - see the fallback comment in run() for why
# this only ever applies to the glossary filter specifically.
_DEFAULT_MIN_USEFUL_CHUNKS = 1


class AgenticRagRetrieval:
    """Study Agent's bridge into the existing RAG pipeline: takes an
    already-processed query, calls the RAG pipeline's retrieval stage
    (embedding, hybrid retrieval, reranking, citations), and returns
    retrieved chunks + citations. No prompt building, no answer generation -
    depends on `IRagRetrievalPipeline` rather than the full `IRagPipeline`-
    style `run()` so this step can never accidentally trigger an LLM answer
    call; answer generation stays a separate, not-yet-built Study Agent
    step.

    The metadata filter that scopes retrieval is never built here - it's
    delegated to `IFilterBuilder`, so this class stays a pure sequencing
    step and never constructs a `MetadataFilter` itself."""

    def __init__(
        self,
        rag_pipeline: IRagRetrievalPipeline,
        filter_builder: IFilterBuilder,
        min_useful_chunks: int = _DEFAULT_MIN_USEFUL_CHUNKS,
    ) -> None:
        self._rag_pipeline = rag_pipeline
        self._filter_builder = filter_builder
        self._min_useful_chunks = min_useful_chunks

    async def run(
        self,
        processed_query: ProcessedQuery,
        intent_prediction: IntentPrediction,
        document_ids: tuple[str, ...] | None = None,
        subjects: tuple[str, ...] | None = None,
    ) -> RagRetrievalResult:
        metadata_filter = self._filter_builder.build(
            processed_query, intent_prediction, document_ids=document_ids, subjects=subjects
        )
        result = await self._rag_pipeline.retrieve(processed_query, metadata_filter=metadata_filter)

        # Why this fallback exists: FilterBuilder routes a "define"/"meaning
        # of"-style query to content_type="glossary" so genuine glossary
        # terms (Liberty, Justice, ...) retrieve precisely. But some concepts
        # (e.g. "Public Opinion") are only ever defined in the textbook's
        # body prose, never as their own Glossary entry - for those, the
        # glossary-scoped retrieval deterministically returns unusable
        # context even though the answer exists elsewhere in the same book.
        # Retrying once without the content_type constraint recovers that
        # case without touching genuine glossary lookups (which already found
        # enough and skip this branch) or any non-glossary query (which never
        # takes this branch at all, since the filter it received back isn't
        # the glossary one). Only content_type is relaxed - the caller's
        # explicit book/subject selection (document_id/subject scoping) must
        # survive the retry, or the fallback would answer from material the
        # user excluded.
        is_glossary_filter = metadata_filter is not None and metadata_filter.equals.get("content_type") == GLOSSARY_CONTENT_TYPE
        if is_glossary_filter and len(result.retrieved_chunks) < self._min_useful_chunks:
            fallback_filter = metadata_filter.without("content_type")
            result = await self._rag_pipeline.retrieve(processed_query, metadata_filter=fallback_filter)

        return result
