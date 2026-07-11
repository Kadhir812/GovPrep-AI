from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from agents.study.formatting.study_response_formatter import StudyResponseFormatter
from agents.study.generation.study_answer_generator import StudyAnswerGenerator
from agents.study.intent.intent_classifier import IntentClassifier
from agents.study.prompting.study_prompt_builder import StudyPromptBuilder
from agents.study.prompting.templates import INSUFFICIENT_EVIDENCE_NOTICE
from agents.study.retrieval.agentic_rag import AgenticRagRetrieval
from agents.study.retrieval.filter_builder import FilterBuilder
from agents.study.retrieval.null_filter_builder import NullFilterBuilder
from agents.study.study_agent_pipeline import StudyAgentPipeline
from api.v1.dependencies.documents import get_document_repository
from core.config.settings import Settings, get_settings
from domain.interfaces.document_repository import IDocumentRepository
from rag.citations.citation_generator import CitationGenerator
from rag.embeddings.embedding_service_factory import build_embedding_service
from rag.generation.fallback_answer_generator import FallbackAnswerGenerator
from rag.generation.groq_answer_generator import GroqAnswerGenerator
from rag.generation.openai_answer_generator import OpenAIAnswerGenerator
from rag.instrumentation.instrumented_answer_generator import InstrumentedAnswerGenerator
from rag.instrumentation.instrumented_keyword_index import InstrumentedKeywordIndex
from rag.instrumentation.instrumented_reranker import InstrumentedReranker
from rag.instrumentation.instrumented_study_agent_pipeline import InstrumentedStudyAgentPipeline
from rag.instrumentation.instrumented_vector_index import InstrumentedVectorIndex
from rag.query_processing.query_expander import QueryExpander
from rag.query_processing.query_processor import QueryProcessor
from rag.retrieval.bm25_index_cache import get_cached_bm25_index
from rag.retrieval.bm25_reranker import BM25Reranker
from rag.retrieval.hybrid_retriever import HybridRetriever
from rag.retrieval.vector_index import ChromaVectorIndex
from services.knowledge_base.rag_retrieval_service import RagRetrievalService
from services.knowledge_base.subject_catalog import get_cached_subjects


def get_available_subjects(settings: Annotated[Settings, Depends(get_settings)]) -> list[str]:
    """Distinct subject values in the ingested corpus, for the Study page's
    subject selector - served from the process-level SubjectCatalog cache,
    rescanned only when the collection's chunk count changes."""
    vector_index = ChromaVectorIndex(
        persist_dir=settings.chroma_persist_dir, collection_name=settings.chroma_collection_name
    )
    return get_cached_subjects(vector_index, settings.chroma_persist_dir, settings.chroma_collection_name)


def get_study_agent_pipeline(
    document_repository: Annotated[IDocumentRepository, Depends(get_document_repository)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> InstrumentedStudyAgentPipeline:
    """Composes one Study Agent request's collaborators. Swapping any stage
    (a different reranker, embedding model, etc.) only requires changing the
    construction here - StudyAgentPipeline itself only knows interfaces.

    Each retrieval/generation stage is wrapped in a Prometheus instrumentation
    decorator (see rag/instrumentation/) purely for rag_* metrics - the
    decorators delegate every call unchanged, so no retrieval/generation
    business logic is affected."""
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
            vector_index=InstrumentedVectorIndex(vector_index),
            keyword_index=InstrumentedKeywordIndex(keyword_index),
            candidate_pool_size=settings.retrieval_candidate_pool_size,
            rrf_k=settings.retrieval_rrf_k,
        ),
        reranker=InstrumentedReranker(BM25Reranker()),
        citation_generator=CitationGenerator(),
        document_repository=document_repository,
        query_expander=query_expander,
        rerank_top_k=settings.retrieval_rerank_top_k,
    )

    filter_builder = FilterBuilder() if settings.retrieval_metadata_filtering_enabled else NullFilterBuilder()

    answer_generator = FallbackAnswerGenerator(
        primary=OpenAIAnswerGenerator(
            api_key=settings.openai_api_key, no_context_answer=INSUFFICIENT_EVIDENCE_NOTICE
        ),
        fallback=GroqAnswerGenerator(
            api_key=settings.groq_api_key,
            model=settings.groq_model,
            no_context_answer=INSUFFICIENT_EVIDENCE_NOTICE,
        ),
    )

    pipeline = StudyAgentPipeline(
        query_processor=QueryProcessor(),
        intent_classifier=IntentClassifier(),
        agentic_rag=AgenticRagRetrieval(rag_pipeline=retrieval_service, filter_builder=filter_builder),
        prompt_builder=StudyPromptBuilder(),
        answer_generator=StudyAnswerGenerator(answer_generator=InstrumentedAnswerGenerator(answer_generator)),
        response_formatter=StudyResponseFormatter(),
    )

    return InstrumentedStudyAgentPipeline(pipeline)
