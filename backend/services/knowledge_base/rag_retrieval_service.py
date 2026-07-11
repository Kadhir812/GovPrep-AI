import dataclasses
import uuid

from domain.entities.metadata_filter import MetadataFilter
from domain.entities.processed_query import ProcessedQuery
from domain.entities.rag_retrieval_result import RagRetrievalResult
from domain.entities.scored_chunk import ScoredChunk
from domain.interfaces.citation_generator import ICitationGenerator
from domain.interfaces.document_repository import IDocumentRepository
from domain.interfaces.embedding_service import IEmbeddingService
from domain.interfaces.query_expander import IQueryExpander
from domain.interfaces.rag_retrieval_pipeline import IRagRetrievalPipeline
from domain.interfaces.reranker import IReranker
from domain.interfaces.retriever import IRetriever
from rag.retrieval.tokenizer import tokenize

DEFAULT_RETRIEVAL_TOP_K = 20
DEFAULT_RERANK_TOP_K = 5


def _build_expanded_embedding_text(normalized_query: str, expansion_terms: tuple[str, ...]) -> str:
    if not expansion_terms:
        return normalized_query
    return f"{normalized_query} {' '.join(expansion_terms)}"


def _with_expanded_keywords(processed_query: ProcessedQuery, expansion_terms: tuple[str, ...]) -> ProcessedQuery:
    """Returns a NEW ProcessedQuery for the retrieval call only - same
    original_query/normalized_query, with expansion-derived tokens appended
    to .keywords. The caller's own `processed_query` is never mutated or
    replaced, so reranking/citations/prompting downstream still see the
    user's literal question."""
    if not expansion_terms:
        return processed_query

    seen = set(processed_query.keywords)
    expansion_tokens: list[str] = []
    for term in expansion_terms:
        for token in tokenize(term):
            if token in seen:
                continue
            seen.add(token)
            expansion_tokens.append(token)

    if not expansion_tokens:
        return processed_query
    return dataclasses.replace(processed_query, keywords=processed_query.keywords + tuple(expansion_tokens))


class RagRetrievalService(IRagRetrievalPipeline):
    """Retrieval-only half of the RAG workflow: embed query -> hybrid
    retrieval -> reranking -> citations. No prompt building, no answer
    generation - the single source of truth for retrieval logic shared by
    RagPipeline (which layers prompt building + answer generation on top for
    the full `/ask`-style workflow, see rag_pipeline.py) and the Study
    Agent's AgenticRagRetrieval (agents/study/retrieval/agentic_rag.py),
    which must never risk triggering an answer-generation call.

    Deterministic query expansion (IQueryExpander) broadens BM25 and dense
    retrieval only - it builds a separate embedding-input string and a
    separate ProcessedQuery copy (extra .keywords only) for the retriever
    call; reranking still runs against the original, unexpanded query, since
    reranking's job is judging literal relevance to what the user actually
    asked, not broadened recall."""

    def __init__(
        self,
        embedding_service: IEmbeddingService,
        retriever: IRetriever,
        reranker: IReranker,
        citation_generator: ICitationGenerator,
        document_repository: IDocumentRepository,
        query_expander: IQueryExpander,
        retrieval_top_k: int = DEFAULT_RETRIEVAL_TOP_K,
        rerank_top_k: int = DEFAULT_RERANK_TOP_K,
    ) -> None:
        self._embedding_service = embedding_service
        self._retriever = retriever
        self._reranker = reranker
        self._citation_generator = citation_generator
        self._document_repository = document_repository
        self._query_expander = query_expander
        self._retrieval_top_k = retrieval_top_k
        self._rerank_top_k = rerank_top_k

    async def retrieve(
        self, processed_query: ProcessedQuery, metadata_filter: MetadataFilter | None = None
    ) -> RagRetrievalResult:
        expansion_terms = self._query_expander.expand(processed_query)

        embedding_text = _build_expanded_embedding_text(processed_query.normalized_query, expansion_terms)
        query_embedding = self._embedding_service.embed_query(embedding_text)

        retrieval_query = _with_expanded_keywords(processed_query, expansion_terms)
        retrieved = self._retriever.retrieve(
            retrieval_query, query_embedding, top_k=self._retrieval_top_k, metadata_filter=metadata_filter
        )

        # Original, unexpanded query - reranking judges literal relevance,
        # not broadened recall (see class docstring).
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
