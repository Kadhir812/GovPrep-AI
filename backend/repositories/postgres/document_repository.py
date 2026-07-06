import uuid

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.exceptions.document import DocumentNotFoundError
from db.models.knowledge_base.document import DocumentModel
from domain.entities.document import Document, DocumentSource, DocumentStatus
from domain.interfaces.document_repository import IDocumentRepository


def _to_entity(model: DocumentModel) -> Document:
    return Document(
        id=model.id,
        title=model.title,
        filename=model.filename,
        file_type=model.file_type,
        source=model.source,
        language=model.language,
        uploaded_at=model.uploaded_at,
        updated_at=model.updated_at,
        status=model.status,
        hash=model.hash,
        total_pages=model.total_pages,
    )


class SqlAlchemyDocumentRepository(IDocumentRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_hash(self, hash_: str) -> Document | None:
        result = await self._session.execute(select(DocumentModel).where(DocumentModel.hash == hash_))
        model = result.scalar_one_or_none()
        return _to_entity(model) if model else None

    async def get_by_id(self, document_id: uuid.UUID) -> Document | None:
        result = await self._session.execute(select(DocumentModel).where(DocumentModel.id == document_id))
        model = result.scalar_one_or_none()
        return _to_entity(model) if model else None

    async def list_all(self, limit: int, offset: int) -> list[Document]:
        result = await self._session.execute(
            select(DocumentModel).order_by(DocumentModel.uploaded_at.desc()).limit(limit).offset(offset)
        )
        return [_to_entity(model) for model in result.scalars().all()]

    async def count(self) -> int:
        result = await self._session.execute(select(func.count()).select_from(DocumentModel))
        return result.scalar_one()

    async def delete(self, document_id: uuid.UUID) -> None:
        await self._session.execute(delete(DocumentModel).where(DocumentModel.id == document_id))

    async def create(
        self,
        title: str,
        filename: str,
        file_type: str,
        source: DocumentSource,
        hash_: str,
    ) -> Document:
        model = DocumentModel(
            title=title, filename=filename, file_type=file_type, source=source, hash=hash_
        )
        self._session.add(model)
        await self._session.flush()
        await self._session.refresh(model)
        return _to_entity(model)

    async def update_status(self, document_id: uuid.UUID, status: DocumentStatus) -> Document:
        model = await self._get_or_raise(document_id)
        model.status = status
        await self._session.flush()
        await self._session.refresh(model)
        return _to_entity(model)

    async def update_extracted_metadata(
        self, document_id: uuid.UUID, language: str | None, total_pages: int | None
    ) -> Document:
        model = await self._get_or_raise(document_id)
        model.language = language
        model.total_pages = total_pages
        await self._session.flush()
        await self._session.refresh(model)
        return _to_entity(model)

    async def _get_or_raise(self, document_id: uuid.UUID) -> DocumentModel:
        result = await self._session.execute(select(DocumentModel).where(DocumentModel.id == document_id))
        model = result.scalar_one_or_none()
        if model is None:
            raise DocumentNotFoundError(f"Document {document_id} not found")
        return model
