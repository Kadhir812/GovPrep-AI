from core.config.settings import Settings
from domain.interfaces.embedding_service import IEmbeddingService
from rag.embeddings.fallback_embedding_service import FallbackEmbeddingService
from rag.embeddings.gemini_embedding_service import GeminiEmbeddingService
from rag.embeddings.openai_embedding_service import OpenAIEmbeddingService


def build_embedding_service(settings: Settings) -> IEmbeddingService:
    """The one place every call site (ingestion, Study query, Test
    generation) builds its embedding service from - OpenAI primary, Gemini
    fallback. Must be used identically everywhere embeddings are produced;
    see FallbackEmbeddingService's docstring for why a query-only or
    ingestion-only fallback would be unsafe."""
    return FallbackEmbeddingService(
        primary=OpenAIEmbeddingService(
            api_key=settings.openai_api_key,
            model=settings.embedding_model,
            batch_size=settings.embedding_batch_size,
            max_retries=settings.embedding_max_retries,
            retry_base_delay_seconds=settings.embedding_retry_base_delay_seconds,
        ),
        fallback=GeminiEmbeddingService(
            api_key=settings.gemini_api_key,
            model=settings.gemini_embedding_model,
        ),
    )
