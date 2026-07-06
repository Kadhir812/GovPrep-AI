import hashlib
import logging
from concurrent.futures import ThreadPoolExecutor
from threading import Lock

from openai import APIConnectionError, APITimeoutError, InternalServerError, OpenAI, RateLimitError

from core.exceptions.embedding import EmbeddingError
from domain.entities.chunk import Chunk
from domain.entities.embedding import Embedding
from domain.interfaces.embedding_service import IEmbeddingService
from rag.embeddings.retry import retry_with_backoff

_RETRYABLE_ERRORS = (RateLimitError, APIConnectionError, APITimeoutError, InternalServerError)

_logger = logging.getLogger(__name__)


class OpenAIEmbeddingService(IEmbeddingService):
    def __init__(
        self,
        api_key: str | None = None,
        model: str = "text-embedding-3-large",
        dimensions: int = 1024,
        batch_size: int = 100,
        max_retries: int = 3,
        retry_base_delay_seconds: float = 1.0,
        request_timeout: float = 120.0,
        max_concurrent_requests: int = 3,
        show_progress: bool = True,
        cache_embeddings: bool = True,
        client: OpenAI | None = None,
    ) -> None:
        if batch_size <= 0:
            raise ValueError("batch_size must be positive")
        if max_concurrent_requests <= 0:
            raise ValueError("max_concurrent_requests must be positive")
        self._client = client or OpenAI(api_key=api_key, max_retries=0, timeout=request_timeout)
        self._model = model
        self._dimensions = dimensions
        self._batch_size = batch_size
        self._max_retries = max_retries
        self._retry_base_delay_seconds = retry_base_delay_seconds
        self._max_concurrent_requests = max_concurrent_requests
        self._show_progress = show_progress
        self._cache_embeddings = cache_embeddings
        self._cache: dict[tuple[str, int, str], list[float]] = {}
        self._cache_lock = Lock()

    def embed(self, chunks: list[Chunk]) -> list[Embedding]:
        if not chunks:
            return []

        cached, uncached = self._split_cached(chunks)
        batches = [uncached[i : i + self._batch_size] for i in range(0, len(uncached), self._batch_size)]

        fresh: list[Embedding] = []
        if batches:
            completed = 0
            progress_lock = Lock()

            def run_batch(batch: list[Chunk]) -> list[Embedding]:
                nonlocal completed
                result = self._embed_batch(batch)
                if self._show_progress:
                    with progress_lock:
                        completed += 1
                        _logger.info("Embedded batch %d/%d (%d chunks)", completed, len(batches), len(batch))
                return result

            workers = min(self._max_concurrent_requests, len(batches))
            with ThreadPoolExecutor(max_workers=workers) as executor:
                for result in executor.map(run_batch, batches):
                    fresh.extend(result)

        by_index = {e.chunk_index: e for e in (*cached, *fresh)}
        return [by_index[chunk.index] for chunk in chunks]

    def embed_query(self, text: str) -> list[float]:
        if self._cache_embeddings:
            with self._cache_lock:
                cached = self._cache.get(self._cache_key(text))
            if cached is not None:
                return cached

        try:
            response = retry_with_backoff(
                lambda: self._client.embeddings.create(
                    model=self._model,
                    input=[text],
                    dimensions=self._dimensions,
                ),
                retryable_exceptions=_RETRYABLE_ERRORS,
                max_retries=self._max_retries,
                base_delay_seconds=self._retry_base_delay_seconds,
            )
        except _RETRYABLE_ERRORS as exc:
            raise EmbeddingError(f"Query embedding request failed after {self._max_retries} retries") from exc

        vector = response.data[0].embedding
        if self._cache_embeddings:
            with self._cache_lock:
                self._cache[self._cache_key(text)] = vector
        return vector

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

    def _embed_batch(self, batch: list[Chunk]) -> list[Embedding]:
        try:
            response = retry_with_backoff(
                lambda: self._client.embeddings.create(
                    model=self._model,
                    input=[chunk.embed_text for chunk in batch],
                    dimensions=self._dimensions,
                ),
                retryable_exceptions=_RETRYABLE_ERRORS,
                max_retries=self._max_retries,
                base_delay_seconds=self._retry_base_delay_seconds,
            )
        except _RETRYABLE_ERRORS as exc:
            raise EmbeddingError(f"Embedding request failed after {self._max_retries} retries") from exc

        results: list[Embedding] = []
        for item in response.data:
            chunk = batch[item.index]
            results.append(Embedding(chunk_index=chunk.index, vector=item.embedding, model=self._model))
            if self._cache_embeddings:
                with self._cache_lock:
                    self._cache[self._cache_key(chunk.embed_text)] = item.embedding

        return results
