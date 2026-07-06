import uuid
from abc import ABC, abstractmethod

from domain.entities.chunk import Chunk
from domain.entities.chunk_record import ChunkRecord


class IChunkRepository(ABC):
    @abstractmethod
    async def create_many(
        self, document_id: uuid.UUID, chunks: list[Chunk], ids: list[uuid.UUID] | None = None
    ) -> list[ChunkRecord]: ...

    @abstractmethod
    async def get_by_document_id(self, document_id: uuid.UUID) -> list[ChunkRecord]: ...

    @abstractmethod
    async def delete_by_document_id(self, document_id: uuid.UUID) -> None: ...
