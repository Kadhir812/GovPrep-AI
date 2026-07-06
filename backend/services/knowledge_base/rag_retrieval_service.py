import uuid

from domain.entities.processed_query import ProcessedQuery
from domain.entities.rag_retrieval_result import RagRetrievalResult
from domain.entities.scored_chunk import ScoredChunk
from domain.interfaces.citation_generator import ICitationGenerator
from domain.interfaces.document_repository import IDocumentRepository
from domain.interfaces.embedding_service import IEmbeddingService
from domain.interfaces.rag_retrieval_pipeline import IRagRetrievalPipeline
from domain.interfaces.reranker import IReranker
from domain.interfaces.retriever import IRetriever

DEFAULT_RETRIEVAL_TOP_K = 20
DEFAULT_RERANK_TOP_K = 5


class RagRetrievalService(IRagRetrievalPipeline):
    """Retrieval-only half of the RAG workflow: embed query -> hybrid
    retrieval -> reranking -> citations. No prompt building, no answer
    generation - the single source of truth for retrieval logic shared by
    RagPipeline (which layers prompt building + answer generation on top for
    the full `/ask`-style workflow, see rag_pipeline.py) and the Study
    Agent's AgenticRagRetrieval (agents/study/retrieval/agentic_rag.py),
    which must never risk triggering an answer-generation call."""

    def __init__(
        self,
        embedding_service: IEmbeddingService,
        retriever: IRetriever,
        reranker: IReranker,
        citation_generator: ICitationGenerator,
        document_repository: IDocumentRepository,
        retrieval_top_k: int = DEFAULT_RETRIEVAL_TOP_K,
        rerank_top_k: int = DEFAULT_RERANK_TOP_K,
    ) -> None:
        self._embedding_service = embedding_service
        self._retriever = retriever
        self._reranker = reranker
        self._citation_generator = citation_generator
        self._document_repository = document_repository
        self._retrieval_top_k = retrieval_top_k
        self._rerank_top_k = rerank_top_k

    async def retrieve(self, processed_query: ProcessedQuery) -> RagRetrievalResult:
        query_embedding = self._embedding_service.embed_query(processed_query.normalized_query)
        retrieved = self._retriever.retrieve(processed_query, query_embedding, top_k=self._retrieval_top_k)

        reranked = self._reranker.rerank(processed_query, retrieved, top_k=self._rerank_top_k)

        document_names = await self._resolve_document_names(reranked)
        citations = self._citation_generator.generate(reranked, document_names)

        return RagRetrievalResult(
            retrieved_chunks=tuple(reranked),
            citations=tuple(citations),
        )

    async def _resolve_document_names(self, chunks: list[ScoredChunk]) -> dict[str, str]:
        document_ids = {chunk.metadata.get("document_id") for chunk in chunks if chunk.metadata.get("document_id")}

        names: dict[str, str] = {}
        for document_id in document_ids:
            try:
                parsed_id = uuid.UUID(str(document_id))
            except ValueError:
                continue
            document = await self._document_repository.get_by_id(parsed_id)
            if document is not None:
                names[str(document_id)] = document.title
        return names
