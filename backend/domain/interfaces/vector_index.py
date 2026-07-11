from abc import ABC, abstractmethod

from domain.entities.indexed_chunk import IndexedChunk
from domain.entities.metadata_filter import MetadataFilter
from domain.entities.scored_chunk import ScoredChunk


class IVectorIndex(ABC):
    """Read side of vector search - separate from IVectorStore (write side,
    see repositories/chroma/chroma_vector_store.py) so a caller that only
    needs to search doesn't also depend on insert/update/delete."""

    @abstractmethod
    def search(
        self, query_embedding: list[float], top_k: int, metadata_filter: MetadataFilter | None = None
    ) -> list[ScoredChunk]: ...

    @abstractmethod
    def get_all(self) -> list[IndexedChunk]: ...

    @abstractmethod
    def count(self) -> int:
        """Cheap, metadata-only count of indexed chunks - deliberately
        separate from get_all() so a caller that only needs to know "has
        this collection changed" (e.g. a BM25 index cache) never pays for a
        full document/metadata fetch just to check."""
        ...
