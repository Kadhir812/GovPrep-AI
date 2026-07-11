from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from agents.testmc.analytics.analytics_service import AnalyticsService
from agents.testmc.evaluation.evaluation_service import EvaluationService
from agents.testmc.generation.fallback_mcq_generator import FallbackMcqGenerator
from agents.testmc.generation.groq_mcq_generator import GroqMcqGenerator
from agents.testmc.generation.openai_mcq_generator import OpenAIMcqGenerator
from agents.testmc.generation.test_generator_service import TestGeneratorService
from agents.testmc.instrumentation.instrumented_evaluation_service import InstrumentedEvaluationService
from agents.testmc.instrumentation.instrumented_test_generator_service import InstrumentedTestGeneratorService
from api.v1.dependencies.documents import get_document_repository
from core.config.settings import Settings, get_settings
from db.session import get_db
from domain.interfaces.answer_repository import IAnswerRepository
from domain.interfaces.document_repository import IDocumentRepository
from domain.interfaces.question_repository import IQuestionRepository
from domain.interfaces.score_repository import IScoreRepository
from domain.interfaces.test_attempt_repository import ITestAttemptRepository
from domain.interfaces.test_repository import ITestRepository
from rag.citations.citation_generator import CitationGenerator
from rag.embeddings.embedding_service_factory import build_embedding_service
from rag.query_processing.query_expander import QueryExpander
from rag.query_processing.query_processor import QueryProcessor
from rag.retrieval.bm25_index_cache import get_cached_bm25_index
from rag.retrieval.bm25_reranker import BM25Reranker
from rag.retrieval.hybrid_retriever import HybridRetriever
from rag.retrieval.vector_index import ChromaVectorIndex
from repositories.postgres.answer_repository import SqlAlchemyAnswerRepository
from repositories.postgres.question_repository import SqlAlchemyQuestionRepository
from repositories.postgres.score_repository import SqlAlchemyScoreRepository
from repositories.postgres.test_attempt_repository import SqlAlchemyTestAttemptRepository
from repositories.postgres.test_repository import SqlAlchemyTestRepository
from repositories.postgres.unit_of_work import SqlAlchemyUnitOfWork
from services.knowledge_base.rag_retrieval_service import RagRetrievalService


def get_test_repository(session: Annotated[AsyncSession, Depends(get_db)]) -> ITestRepository:
    return SqlAlchemyTestRepository(session)


def get_question_repository(session: Annotated[AsyncSession, Depends(get_db)]) -> IQuestionRepository:
    return SqlAlchemyQuestionRepository(session)


def get_test_attempt_repository(session: Annotated[AsyncSession, Depends(get_db)]) -> ITestAttemptRepository:
    return SqlAlchemyTestAttemptRepository(session)


def get_answer_repository(session: Annotated[AsyncSession, Depends(get_db)]) -> IAnswerRepository:
    return SqlAlchemyAnswerRepository(session)


def get_score_repository(session: Annotated[AsyncSession, Depends(get_db)]) -> IScoreRepository:
    return SqlAlchemyScoreRepository(session)


def get_test_generator_service(
    document_repository: Annotated[IDocumentRepository, Depends(get_document_repository)],
    test_repository: Annotated[ITestRepository, Depends(get_test_repository)],
    question_repository: Annotated[IQuestionRepository, Depends(get_question_repository)],
    session: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> InstrumentedTestGeneratorService:
    """Composes one Test Agent generation request's collaborators, the same
    RAG retrieval stack get_study_agent_pipeline (see
    api/v1/dependencies/study.py) already assembles for the Study Agent -
    swapping any stage only requires changing the construction here.

    Wrapped in InstrumentedTestGeneratorService purely for test_* metrics -
    the decorator delegates generate() unchanged, so no generation business
    logic is affected."""
    vector_index = ChromaVectorIndex(
        persist_dir=settings.chroma_persist_dir, collection_name=settings.chroma_collection_name
    )
    keyword_index = get_cached_bm25_index(vector_index, settings.chroma_persist_dir, settings.chroma_collection_name)

    query_expander = (
        QueryExpander() if settings.retrieval_query_expansion_enabled else QueryExpander(expansion_rules={})
    )

    retrieval_service = RagRetrievalService(
        embedding_service=build_embedding_service(settings),
        retriever=HybridRetriever(
            vector_index=vector_index,
            keyword_index=keyword_index,
            candidate_pool_size=settings.retrieval_candidate_pool_size,
            rrf_k=settings.retrieval_rrf_k,
        ),
        reranker=BM25Reranker(),
        citation_generator=CitationGenerator(),
        document_repository=document_repository,
        query_expander=query_expander,
        rerank_top_k=settings.retrieval_rerank_top_k,
    )

    service = TestGeneratorService(
        query_processor=QueryProcessor(),
        rag_retrieval_pipeline=retrieval_service,
        mcq_generator=FallbackMcqGenerator(
            primary=OpenAIMcqGenerator(api_key=settings.openai_api_key),
            fallback=GroqMcqGenerator(api_key=settings.groq_api_key, model=settings.groq_model),
        ),
        test_repository=test_repository,
        question_repository=question_repository,
        unit_of_work=SqlAlchemyUnitOfWork(session),
    )

    return InstrumentedTestGeneratorService(service)


def get_evaluation_service(
    question_repository: Annotated[IQuestionRepository, Depends(get_question_repository)],
    test_attempt_repository: Annotated[ITestAttemptRepository, Depends(get_test_attempt_repository)],
    answer_repository: Annotated[IAnswerRepository, Depends(get_answer_repository)],
    score_repository: Annotated[IScoreRepository, Depends(get_score_repository)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> InstrumentedEvaluationService:
    """Wrapped in InstrumentedEvaluationService purely for test_* metrics -
    the decorator delegates evaluate() unchanged, so no evaluation business
    logic is affected."""
    service = EvaluationService(
        question_repository=question_repository,
        test_attempt_repository=test_attempt_repository,
        answer_repository=answer_repository,
        score_repository=score_repository,
        unit_of_work=SqlAlchemyUnitOfWork(session),
    )
    return InstrumentedEvaluationService(service)


def get_analytics_service(
    test_attempt_repository: Annotated[ITestAttemptRepository, Depends(get_test_attempt_repository)],
    score_repository: Annotated[IScoreRepository, Depends(get_score_repository)],
    answer_repository: Annotated[IAnswerRepository, Depends(get_answer_repository)],
    question_repository: Annotated[IQuestionRepository, Depends(get_question_repository)],
) -> AnalyticsService:
    return AnalyticsService(
        test_attempt_repository=test_attempt_repository,
        score_repository=score_repository,
        answer_repository=answer_repository,
        question_repository=question_repository,
    )
