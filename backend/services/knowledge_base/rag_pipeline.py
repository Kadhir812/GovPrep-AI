from domain.entities.metadata_filter import MetadataFilter
from domain.entities.processed_query import ProcessedQuery
from domain.entities.rag_result import RagResult
from domain.entities.rag_retrieval_result import RagRetrievalResult
from domain.interfaces.answer_generator import IAnswerGenerator
from domain.interfaces.citation_generator import ICitationGenerator
from domain.interfaces.document_repository import IDocumentRepository
from domain.interfaces.embedding_service import IEmbeddingService
from domain.interfaces.prompt_builder import IPromptBuilder
from domain.interfaces.query_expander import IQueryExpander
from domain.interfaces.query_processor import IQueryProcessor
from domain.interfaces.rag_retrieval_pipeline import IRagRetrievalPipeline
from domain.interfaces.reranker import IReranker
from domain.interfaces.retriever import IRetriever
from services.knowledge_base.rag_retrieval_service import (
    DEFAULT_RERANK_TOP_K,
    DEFAULT_RETRIEVAL_TOP_K,
    RagRetrievalService,
)


class RagPipeline(IRagRetrievalPipeline):
    """Orchestrates one query end-to-end: query processing -> hybrid
    retrieval -> reranking -> prompt building -> answer generation ->
    citation generation. Every step is a constructor-injected interface, so
    any single step (a different retriever, reranker, LLM, etc.) can be
    swapped without touching this class. Purely sequential method calls -
    no agent framework, no planning/tool-use loop, no LangGraph.

    Retrieval (embed -> hybrid retrieval -> rerank -> citations, no prompt/
    answer generation) is delegated to RagRetrievalService, and also exposed
    directly via `retrieve()`, so a caller that needs retrieval without
    answer generation - e.g. the Study Agent's Agentic RAG step, see
    `agents/study/retrieval/agentic_rag.py` - can depend on
    `IRagRetrievalPipeline` without duplicating this pipeline's retrieval
    logic or constructing this pipeline's unrelated prompt/answer-generation
    collaborators."""

    def __init__(
        self,
        query_processor: IQueryProcessor,
        embedding_service: IEmbeddingService,
        retriever: IRetriever,
        reranker: IReranker,
        prompt_builder: IPromptBuilder,
        answer_generator: IAnswerGenerator,
        citation_generator: ICitationGenerator,
        document_repository: IDocumentRepository,
        query_expander: IQueryExpander,
        retrieval_top_k: int = DEFAULT_RETRIEVAL_TOP_K,
        rerank_top_k: int = DEFAULT_RERANK_TOP_K,
    ) -> None:
        self._query_processor = query_processor
        self._prompt_builder = prompt_builder
        self._answer_generator = answer_generator
        self._retrieval_service = RagRetrievalService(
            embedding_service=embedding_service,
            retriever=retriever,
            reranker=reranker,
            citation_generator=citation_generator,
            document_repository=document_repository,
            query_expander=query_expander,
            retrieval_top_k=retrieval_top_k,
            rerank_top_k=rerank_top_k,
        )

    async def run(self, user_query: str) -> RagResult:
        processed_query = self._query_processor.process(user_query)
        retrieval_result = await self.retrieve(processed_query)

        prompt = self._prompt_builder.build(processed_query.original_query, list(retrieval_result.retrieved_chunks))
        generated = self._answer_generator.generate(prompt)

        return RagResult(
            answer=generated.answer,
            citations=retrieval_result.citations,
            retrieved_chunks=retrieval_result.retrieved_chunks,
        )

    async def retrieve(
        self, processed_query: ProcessedQuery, metadata_filter: MetadataFilter | None = None
    ) -> RagRetrievalResult:
        return await self._retrieval_service.retrieve(processed_query, metadata_filter=metadata_filter)
