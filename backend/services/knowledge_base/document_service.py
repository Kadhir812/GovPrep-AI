import asyncio
import uuid
from pathlib import Path

from core.exceptions.document import DocumentNotFoundError
from core.exceptions.vector_store import VectorStoreError
from domain.entities.document import Document, DocumentStatus
from domain.entities.document_progress import DocumentProgress
from domain.interfaces.chunk_repository import IChunkRepository
from domain.interfaces.document_repository import IDocumentRepository
from domain.interfaces.unit_of_work import IUnitOfWork
from domain.interfaces.vector_store import IVectorStore
from services.knowledge_base.ingestion_progress import progress_reporter

_PROGRESS_BY_STATUS: dict[DocumentStatus, int] = {
    DocumentStatus.PENDING: 0,
    DocumentStatus.PROCESSING: 50,
    DocumentStatus.COMPLETED: 100,
    DocumentStatus.FAILED: 100,
}


class DocumentService:
    """Read/delete side of the knowledge base API. Ingestion itself is
    DocumentIngestionPipeline (see services/knowledge_base/ingestion_pipeline.py) -
    this service only lists, inspects, and removes documents that pipeline
    already produced."""

    def __init__(
        self,
        document_repository: IDocumentRepository,
        chunk_repository: IChunkRepository,
        vector_store: IVectorStore,
        unit_of_work: IUnitOfWork,
        upload_dir: str,
    ) -> None:
        self._document_repository = document_repository
        self._chunk_repository = chunk_repository
        self._vector_store = vector_store
        self._unit_of_work = unit_of_work
        self._upload_dir = upload_dir

    async def list_documents(self, limit: int, offset: int) -> tuple[list[Document], int]:
        documents = await self._document_repository.list_all(limit=limit, offset=offset)
        total = await self._document_repository.count()
        return documents, total

    async def get_document(self, document_id: uuid.UUID) -> Document:
        document = await self._document_repository.get_by_id(document_id)
        if document is None:
            raise DocumentNotFoundError(f"Document {document_id} not found")
        return document

    async def get_progress(self, document_id: uuid.UUID) -> DocumentProgress:
        document = await self.get_document(document_id)
        chunk_records = await self._chunk_repository.get_by_document_id(document_id)
        # A live stage snapshot (published by the running pipeline) beats the
        # coarse status-mapped percent - but only while the document is
        # actually PROCESSING: a leftover snapshot must never contradict a
        # terminal status.
        snapshot = progress_reporter.get(document_id) if document.status == DocumentStatus.PROCESSING else None
        return DocumentProgress(
            document_id=document.id,
            status=document.status,
            progress_percent=snapshot.percent if snapshot else _PROGRESS_BY_STATUS[document.status],
            chunk_count=len(chunk_records),
            stage=snapshot.stage if snapshot else None,
            detail=(snapshot.detail or None) if snapshot else None,
        )

    async def delete_document(self, document_id: uuid.UUID) -> None:
        document = await self.get_document(document_id)
        chunk_records = await self._chunk_repository.get_by_document_id(document_id)
        vector_ids = [str(record.id) for record in chunk_records]

        # Postgres delete (cascades to chunks + embeddings_metadata) is committed
        # on its own before touching Chroma, so a failure below never leaves a
        # document "deleted" in one store but not the other - worst case is a
        # harmless orphaned vector, never a dangling relational row.
        await self._document_repository.delete(document_id)
        await self._unit_of_work.commit()

        if vector_ids:
            self._delete_vectors_best_effort(vector_ids)

        await asyncio.to_thread(self._delete_file, document)

    def _delete_vectors_best_effort(self, vector_ids: list[str]) -> None:
        try:
            self._vector_store.delete(vector_ids)
        except VectorStoreError:
            pass

    def _delete_file(self, document: Document) -> None:
        extension = Path(document.filename).suffix.lower()
        path = Path(self._upload_dir) / f"{document.id}{extension}"
        path.unlink(missing_ok=True)
