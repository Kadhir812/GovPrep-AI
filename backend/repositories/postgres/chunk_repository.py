import uuid

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models.knowledge_base.chunk import ChunkModel
from domain.entities.chunk import Chunk
from domain.entities.chunk_record import ChunkRecord
from domain.interfaces.chunk_repository import IChunkRepository


def _to_entity(model: ChunkModel) -> ChunkRecord:
    return ChunkRecord(
        id=model.id,
        document_id=model.document_id,
        chunk_index=model.chunk_index,
        text=model.text,
        unit=model.unit,
        section=model.section,
        heading=model.heading,
        heading_path=tuple(model.heading_path),
        content_type=model.content_type,
        page_start=model.page_start,
        page_end=model.page_end,
        token_count=model.token_count,
        created_at=model.created_at,
    )


class SqlAlchemyChunkRepository(IChunkRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create_many(
        self, document_id: uuid.UUID, chunks: list[Chunk], ids: list[uuid.UUID] | None = None
    ) -> list[ChunkRecord]:
        if not chunks:
            return []
        if ids is not None and len(ids) != len(chunks):
            raise ValueError("ids must have the same length as chunks")

        chunk_ids = ids or [uuid.uuid4() for _ in chunks]
        models = [
            ChunkModel(
                id=chunk_id,
                document_id=document_id,
                chunk_index=chunk.index,
                text=chunk.text,
                unit=chunk.unit,
                section=chunk.section,
                heading=chunk.heading,
                heading_path=list(chunk.heading_path),
                content_type=chunk.content_type,
                page_start=chunk.page_start,
                page_end=chunk.page_end,
                token_count=chunk.token_count,
            )
            for chunk_id, chunk in zip(chunk_ids, chunks)
        ]
        self._session.add_all(models)
        await self._session.flush()
        for model in models:
            await self._session.refresh(model)
        return [_to_entity(model) for model in models]

    async def get_by_document_id(self, document_id: uuid.UUID) -> list[ChunkRecord]:
        result = await self._session.execute(
            select(ChunkModel).where(ChunkModel.document_id == document_id).order_by(ChunkModel.chunk_index)
        )
        return [_to_entity(model) for model in result.scalars().all()]

    async def delete_by_document_id(self, document_id: uuid.UUID) -> None:
        await self._session.execute(delete(ChunkModel).where(ChunkModel.document_id == document_id))
