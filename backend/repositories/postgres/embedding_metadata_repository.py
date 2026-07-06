from sqlalchemy.ext.asyncio import AsyncSession

from db.models.knowledge_base.embedding_metadata import EmbeddingMetadataModel
from domain.entities.embedding_metadata import EmbeddingMetadata, EmbeddingMetadataInput
from domain.interfaces.embedding_metadata_repository import IEmbeddingMetadataRepository


def _to_entity(model: EmbeddingMetadataModel) -> EmbeddingMetadata:
    return EmbeddingMetadata(
        id=model.id,
        chunk_id=model.chunk_id,
        vector_id=model.vector_id,
        collection_name=model.collection_name,
        embedding_model=model.embedding_model,
        embedding_dimension=model.embedding_dimension,
        created_at=model.created_at,
    )


class SqlAlchemyEmbeddingMetadataRepository(IEmbeddingMetadataRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create_many(self, records: list[EmbeddingMetadataInput]) -> list[EmbeddingMetadata]:
        if not records:
            return []

        models = [
            EmbeddingMetadataModel(
                chunk_id=record.chunk_id,
                vector_id=record.vector_id,
                collection_name=record.collection_name,
                embedding_model=record.embedding_model,
                embedding_dimension=record.embedding_dimension,
            )
            for record in records
        ]
        self._session.add_all(models)
        await self._session.flush()
        for model in models:
            await self._session.refresh(model)
        return [_to_entity(model) for model in models]
