from abc import ABC, abstractmethod

from domain.entities.chunk import Chunk
from domain.entities.embedding import Embedding


class IEmbeddingService(ABC):
    @abstractmethod
    def embed(self, chunks: list[Chunk]) -> list[Embedding]: ...

    @abstractmethod
    def embed_query(self, text: str) -> list[float]: ...
