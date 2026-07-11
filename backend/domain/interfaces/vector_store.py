from abc import ABC, abstractmethod

from domain.entities.stored_embedding import StoredEmbedding
from domain.entities.vector_record import VectorRecord


class IVectorStore(ABC):
    @abstractmethod
    def insert(self, records: list[VectorRecord]) -> None: ...

    @abstractmethod
    def update(self, records: list[VectorRecord]) -> None: ...

    @abstractmethod
    def delete(self, ids: list[str]) -> None: ...

    @abstractmethod
    def list_ids(self, document_id: str) -> list[str]:
        """Ids of every stored vector belonging to one document - lets
        re-indexing swap a document's vectors (and heal orphans from an
        interrupted earlier run) without touching any other document's."""

    @abstractmethod
    def get_stored_embeddings(self, document_id: str) -> list[StoredEmbedding]:
        """One document's stored vectors with their embed-text fingerprints -
        the input for embedding reuse during re-indexing (see
        services/knowledge_base/embedding_reuse.py). Records written before
        fingerprinting existed come back with an empty hash and are simply
        never reused."""
