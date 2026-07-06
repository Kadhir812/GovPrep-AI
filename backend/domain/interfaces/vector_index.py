from abc import ABC, abstractmethod

from domain.entities.indexed_chunk import IndexedChunk
from domain.entities.scored_chunk import ScoredChunk


class IVectorIndex(ABC):
    """Read side of vector search - separate from IVectorStore (write side,
    see repositories/chroma/chroma_vector_store.py) so a caller that only
    needs to search doesn't also depend on insert/update/delete."""

    @abstractmethod
    def search(self, query_embedding: list[float], top_k: int) -> list[ScoredChunk]: ...

    @abstractmethod
    def get_all(self) -> list[IndexedChunk]: ...
