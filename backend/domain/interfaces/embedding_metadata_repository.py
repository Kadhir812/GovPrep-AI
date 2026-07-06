from abc import ABC, abstractmethod

from domain.entities.embedding_metadata import EmbeddingMetadata, EmbeddingMetadataInput


class IEmbeddingMetadataRepository(ABC):
    @abstractmethod
    async def create_many(self, records: list[EmbeddingMetadataInput]) -> list[EmbeddingMetadata]: ...
