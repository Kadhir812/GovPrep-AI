import uuid
from abc import ABC, abstractmethod

from domain.entities.document import Document, DocumentSource, DocumentStatus


class IDocumentRepository(ABC):
    @abstractmethod
    async def get_by_hash(self, hash_: str) -> Document | None: ...

    @abstractmethod
    async def get_by_id(self, document_id: uuid.UUID) -> Document | None: ...

    @abstractmethod
    async def list_all(self, limit: int, offset: int) -> list[Document]: ...

    @abstractmethod
    async def count(self) -> int: ...

    @abstractmethod
    async def delete(self, document_id: uuid.UUID) -> None: ...

    @abstractmethod
    async def create(
        self,
        title: str,
        filename: str,
        file_type: str,
        source: DocumentSource,
        hash_: str,
    ) -> Document: ...

    @abstractmethod
    async def update_status(self, document_id: uuid.UUID, status: DocumentStatus) -> Document: ...

    @abstractmethod
    async def update_extracted_metadata(
        self, document_id: uuid.UUID, language: str | None, total_pages: int | None
    ) -> Document: ...
