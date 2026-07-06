import logging

from core.exceptions.embedding import EmbeddingError
from domain.entities.chunk import Chunk
from domain.entities.embedding import Embedding
from domain.interfaces.embedding_service import IEmbeddingService

_logger = logging.getLogger(__name__)


class FallbackEmbeddingService(IEmbeddingService):
    """Tries `primary` first; only on EmbeddingError does it retry against
    `fallback`. Wired identically at every call site - ingestion
    (documents.py/tests.py) and query time (study.py) - so a corpus embedded
    by the fallback provider is always searched with a query embedded by
    that same provider. Mixing providers within one Chroma collection would
    silently return meaningless nearest-neighbors rather than a loud error,
    so this is deliberately all-or-nothing per call, not a per-provider
    patchwork."""

    def __init__(self, primary: IEmbeddingService, fallback: IEmbeddingService) -> None:
        self._primary = primary
        self._fallback = fallback

    def embed(self, chunks: list[Chunk]) -> list[Embedding]:
        try:
            return self._primary.embed(chunks)
        except EmbeddingError as primary_error:
            _logger.warning("Primary embedding service failed, falling back: %s", primary_error)
            try:
                return self._fallback.embed(chunks)
            except EmbeddingError as fallback_error:
                raise EmbeddingError(
                    f"Primary and fallback embedding both failed "
                    f"(primary: {primary_error}; fallback: {fallback_error})"
                ) from fallback_error

    def embed_query(self, text: str) -> list[float]:
        try:
            return self._primary.embed_query(text)
        except EmbeddingError as primary_error:
            _logger.warning("Primary embedding service failed, falling back: %s", primary_error)
            try:
                return self._fallback.embed_query(text)
            except EmbeddingError as fallback_error:
                raise EmbeddingError(
                    f"Primary and fallback embedding both failed "
                    f"(primary: {primary_error}; fallback: {fallback_error})"
                ) from fallback_error
