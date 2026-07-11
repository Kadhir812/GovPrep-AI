import uuid

from domain.entities.chunk import Chunk
from domain.entities.document import Document, DocumentSource
from domain.entities.embedding import Embedding
from domain.entities.processed_query import ProcessedQuery
from domain.entities.scored_chunk import ScoredChunk
from domain.entities.source_citation import SourceCitation
from domain.interfaces.citation_generator import ICitationGenerator
from domain.interfaces.document_repository import IDocumentRepository
from domain.interfaces.embedding_service import IEmbeddingService
from domain.interfaces.query_expander import IQueryExpander
from domain.interfaces.reranker import IReranker
from domain.interfaces.retriever import IRetriever
from services.knowledge_base.rag_retrieval_service import RagRetrievalService


class _FakeEmbeddingService(IEmbeddingService):
    def __init__(self) -> None:
        self.embed_query_calls: list[str] = []

    def embed(self, chunks: list[Chunk]) -> list[Embedding]:
        return []

    def embed_query(self, text: str) -> list[float]:
        self.embed_query_calls.append(text)
        return [1.0, 0.0]


class _FakeRetriever(IRetriever):
    def __init__(self) -> None:
        self.received_processed_query: ProcessedQuery | None = None

    def retrieve(self, processed_query, query_embedding, top_k, metadata_filter=None) -> list[ScoredChunk]:
        self.received_processed_query = processed_query
        return []


class _FakeReranker(IReranker):
    def __init__(self) -> None:
        self.received_query: ProcessedQuery | None = None

    def rerank(self, query, chunks, top_k=5) -> list[ScoredChunk]:
        self.received_query = query
        return chunks[:top_k]


class _FakeCitationGenerator(ICitationGenerator):
    def generate(self, chunks, document_names=None) -> list[SourceCitation]:
        return []


class _FakeDocumentRepository(IDocumentRepository):
    async def get_by_hash(self, hash_: str) -> Document | None:
        return None

    async def get_by_id(self, document_id: uuid.UUID) -> Document | None:
        return None

    async def list_all(self, limit: int, offset: int) -> list[Document]:
        return []

    async def count(self) -> int:
        return 0

    async def delete(self, document_id: uuid.UUID) -> None:
        return None

    async def create(self, title, filename, file_type, source: DocumentSource, hash_) -> Document:
        raise NotImplementedError

    async def update_status(self, document_id, status) -> Document:
        raise NotImplementedError

    async def update_extracted_metadata(self, document_id, language, total_pages) -> Document:
        raise NotImplementedError


class _FakeQueryExpander(IQueryExpander):
    def __init__(self, terms_to_return: tuple[str, ...]) -> None:
        self._terms_to_return = terms_to_return

    def expand(self, processed_query: ProcessedQuery) -> tuple[str, ...]:
        return self._terms_to_return


def _query() -> ProcessedQuery:
    return ProcessedQuery(
        original_query="Elements of State", normalized_query="elements of state", keywords=("elements", "state")
    )


def _build_service(expansion_terms: tuple[str, ...]):
    embedding_service = _FakeEmbeddingService()
    retriever = _FakeRetriever()
    reranker = _FakeReranker()
    service = RagRetrievalService(
        embedding_service=embedding_service,
        retriever=retriever,
        reranker=reranker,
        citation_generator=_FakeCitationGenerator(),
        document_repository=_FakeDocumentRepository(),
        query_expander=_FakeQueryExpander(expansion_terms),
    )
    return service, embedding_service, retriever, reranker


async def test_no_expansion_terms_is_a_true_no_op():
    """Backward compatibility: when the expander finds nothing to add, the
    embedding text and the ProcessedQuery passed to the retriever must be
    byte-for-byte what they were before this feature existed."""
    query = _query()
    service, embedding_service, retriever, _ = _build_service(expansion_terms=())

    await service.retrieve(query)

    assert embedding_service.embed_query_calls == [query.normalized_query]
    assert retriever.received_processed_query is query  # same object, not a rebuilt copy


async def test_expansion_terms_are_appended_to_the_embedding_text():
    query = _query()
    service, embedding_service, _, _ = _build_service(expansion_terms=("government", "population"))

    await service.retrieve(query)

    assert embedding_service.embed_query_calls == ["elements of state government population"]


async def test_original_normalized_query_is_never_mutated():
    query = _query()
    original_normalized_query = query.normalized_query
    service, _, _, _ = _build_service(expansion_terms=("government",))

    await service.retrieve(query)

    assert query.normalized_query == original_normalized_query


async def test_expansion_terms_are_appended_to_retrieval_keywords_only():
    query = _query()
    service, _, retriever, _ = _build_service(expansion_terms=("government", "population"))

    await service.retrieve(query)

    retrieval_query = retriever.received_processed_query
    assert retrieval_query is not query  # a distinct object was built for retrieval
    assert retrieval_query.keywords == ("elements", "state", "government", "population")
    # original_query/normalized_query must be identical to the source query - untouched
    assert retrieval_query.original_query == query.original_query
    assert retrieval_query.normalized_query == query.normalized_query


async def test_multi_word_expansion_terms_are_tokenized_into_separate_keywords():
    query = _query()
    service, _, retriever, _ = _build_service(expansion_terms=("representative democracy",))

    await service.retrieve(query)

    retrieval_query = retriever.received_processed_query
    assert "representative" in retrieval_query.keywords
    assert "democracy" in retrieval_query.keywords


async def test_expansion_tokens_already_present_as_keywords_are_not_duplicated():
    query = _query()  # keywords already include "state"
    service, _, retriever, _ = _build_service(expansion_terms=("state government",))

    await service.retrieve(query)

    retrieval_query = retriever.received_processed_query
    assert retrieval_query.keywords.count("state") == 1
    assert "government" in retrieval_query.keywords


async def test_reranker_always_receives_the_original_unexpanded_query():
    """Expansion must broaden BM25 and dense retrieval only - reranking
    judges literal relevance to what the user actually asked."""
    query = _query()
    service, _, _, reranker = _build_service(expansion_terms=("government", "population"))

    await service.retrieve(query)

    assert reranker.received_query is query
    assert reranker.received_query.keywords == ("elements", "state")
