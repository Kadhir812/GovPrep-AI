import hashlib
import logging
from concurrent.futures import ThreadPoolExecutor
from threading import Lock

import httpx

from core.exceptions.embedding import EmbeddingError
from domain.entities.chunk import Chunk
from domain.entities.embedding import Embedding
from domain.interfaces.embedding_service import IEmbeddingService
from rag.embeddings.retry import retry_with_backoff

_RETRYABLE_STATUS_CODES = frozenset({429, 500, 502, 503, 504})

_logger = logging.getLogger(__name__)


class _RetryableGeminiError(Exception):
    """Internal marker for a Gemini HTTP response worth retrying (429/5xx) -
    lets retry_with_backoff match on one exception type, same shape as
    OpenAI/Voyage's SDK-native `_RETRYABLE_ERRORS` tuples. A non-retryable
    response (401/400/404) raises via `raise_for_status()` instead and
    propagates unwrapped, exactly like an OpenAI AuthenticationError would -
    only exhausted-retry failures become EmbeddingError."""


class GeminiEmbeddingService(IEmbeddingService):
    """Same IEmbeddingService contract as OpenAIEmbeddingService/
    VoyageEmbeddingService, backed by Google's Gemini Embedding API (REST via
    httpx - no google-genai SDK dependency, same posture as the Calendar
    integration's direct httpx client). Used as the embedding fallback when
    OpenAI has no usable credits (see FallbackEmbeddingService) - replaces
    Voyage in that role.

    No synchronous batch-embed endpoint exists for this API (only
    single-content `embedContent`, plus an async job-based
    `asyncBatchEmbedContent` unsuited to this synchronous interface), so
    each chunk is its own request; concurrency (`max_concurrent_requests`)
    is applied across those individual requests the same way
    OpenAIEmbeddingService applies it across batches."""

    _BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"

    def __init__(
        self,
        api_key: str = "",
        model: str = "gemini-embedding-001",
        dimensions: int = 1024,
        max_retries: int = 3,
        retry_base_delay_seconds: float = 1.0,
        request_timeout: float = 120.0,
        max_concurrent_requests: int = 3,
        cache_embeddings: bool = True,
        client: httpx.Client | None = None,
    ) -> None:
        if max_concurrent_requests <= 0:
            raise ValueError("max_concurrent_requests must be positive")
        self._api_key = api_key
        self._model = model
        self._dimensions = dimensions
        self._max_retries = max_retries
        self._retry_base_delay_seconds = retry_base_delay_seconds
        self._max_concurrent_requests = max_concurrent_requests
        self._cache_embeddings = cache_embeddings
        self._cache: dict[tuple[str, int, str], list[float]] = {}
        self._cache_lock = Lock()
        self._client = client or httpx.Client(timeout=request_timeout)

    def embed(self, chunks: list[Chunk]) -> list[Embedding]:
        if not chunks:
            return []

        cached, uncached = self._split_cached(chunks)
        fresh: list[Embedding] = []
        if uncached:
            workers = min(self._max_concurrent_requests, len(uncached))
            with ThreadPoolExecutor(max_workers=workers) as executor:
                fresh = list(executor.map(self._embed_chunk, uncached))

        by_index = {e.chunk_index: e for e in (*cached, *fresh)}
        return [by_index[chunk.index] for chunk in chunks]

    def embed_query(self, text: str) -> list[float]:
        if self._cache_embeddings:
            with self._cache_lock:
                cached = self._cache.get(self._cache_key(text))
            if cached is not None:
                return cached

        vector = self._request(text)
        if self._cache_embeddings:
            with self._cache_lock:
                self._cache[self._cache_key(text)] = vector
        return vector

    def _embed_chunk(self, chunk: Chunk) -> Embedding:
        vector = self._request(chunk.embed_text)
        if self._cache_embeddings:
            with self._cache_lock:
                self._cache[self._cache_key(chunk.embed_text)] = vector
        return Embedding(chunk_index=chunk.index, vector=vector, model=self._model)

    def _request(self, text: str) -> list[float]:
        def call() -> list[float]:
            response = self._client.post(
                f"{self._BASE_URL}/{self._model}:embedContent",
                params={"key": self._api_key},
                json={
                    "content": {"parts": [{"text": text}]},
                    "outputDimensionality": self._dimensions,
                },
            )
            if response.status_code in _RETRYABLE_STATUS_CODES:
                raise _RetryableGeminiError(f"Gemini embedding request failed: {response.status_code}")
            response.raise_for_status()
            return response.json()["embedding"]["values"]

        try:
            return retry_with_backoff(
                call,
                retryable_exceptions=(_RetryableGeminiError,),
                max_retries=self._max_retries,
                base_delay_seconds=self._retry_base_delay_seconds,
            )
        except _RetryableGeminiError as exc:
            raise EmbeddingError(f"Embedding request failed after {self._max_retries} retries") from exc

    def _split_cached(self, chunks: list[Chunk]) -> tuple[list[Embedding], list[Chunk]]:
        if not self._cache_embeddings:
            return [], chunks

        cached: list[Embedding] = []
        uncached: list[Chunk] = []
        with self._cache_lock:
            for chunk in chunks:
                vector = self._cache.get(self._cache_key(chunk.embed_text))
                if vector is None:
                    uncached.append(chunk)
                else:
                    cached.append(Embedding(chunk_index=chunk.index, vector=vector, model=self._model))
        return cached, uncached

    def _cache_key(self, text: str) -> tuple[str, int, str]:
        return (self._model, self._dimensions, hashlib.sha256(text.encode("utf-8")).hexdigest())
