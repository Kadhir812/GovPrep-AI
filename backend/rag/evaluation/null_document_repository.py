import uuid

from domain.entities.document import Document, DocumentSource, DocumentStatus
from domain.interfaces.document_repository import IDocumentRepository


class NullDocumentRepository(IDocumentRepository):
    """No-op IDocumentRepository for offline retrieval evaluation: this
    framework only scores chunk ids against benchmark ground truth, never
    displays a citation's document title, so there's no need for a real
    Postgres connection just to construct a RagRetrievalService for
    benchmarking. get_by_id() always returning None is handled gracefully
    already by RagRetrievalService._resolve_document_names (falls back to
    "Unknown document"); every write method is unreachable from the
    read-only retrieve() path this is used for."""

    async def get_by_hash(self, hash_: str) -> Document | None:
        return None

    async def get_by_id(self, document_id: uuid.UUID) -> Document | None:
        return None

    async def list_all(self, limit: int, offset: int) -> list[Document]:
        return []

    async def count(self) -> int:
        return 0

    async def delete(self, document_id: uuid.UUID) -> None:
        raise NotImplementedError("NullDocumentRepository is read-only")

    async def create(self, title: str, filename: str, file_type: str, source: DocumentSource, hash_: str) -> Document:
        raise NotImplementedError("NullDocumentRepository is read-only")

    async def update_status(self, document_id: uuid.UUID, status: DocumentStatus) -> Document:
        raise NotImplementedError("NullDocumentRepository is read-only")

    async def update_extracted_metadata(
        self, document_id: uuid.UUID, language: str | None, total_pages: int | None
    ) -> Document:
        raise NotImplementedError("NullDocumentRepository is read-only")
