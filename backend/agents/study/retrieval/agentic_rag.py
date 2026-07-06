from domain.entities.processed_query import ProcessedQuery
from domain.entities.rag_retrieval_result import RagRetrievalResult
from domain.interfaces.rag_retrieval_pipeline import IRagRetrievalPipeline


class AgenticRagRetrieval:
    """Study Agent's bridge into the existing RAG pipeline: takes an
    already-processed query, calls the RAG pipeline's retrieval stage
    (embedding, hybrid retrieval, reranking, citations), and returns
    retrieved chunks + citations. No prompt building, no answer generation -
    depends on `IRagRetrievalPipeline` rather than the full `IRagPipeline`-
    style `run()` so this step can never accidentally trigger an LLM answer
    call; answer generation stays a separate, not-yet-built Study Agent
    step."""

    def __init__(self, rag_pipeline: IRagRetrievalPipeline) -> None:
        self._rag_pipeline = rag_pipeline

    async def run(self, processed_query: ProcessedQuery) -> RagRetrievalResult:
        return await self._rag_pipeline.retrieve(processed_query)
