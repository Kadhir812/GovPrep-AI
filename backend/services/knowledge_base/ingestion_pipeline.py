import asyncio
import uuid
from pathlib import Path

from core.exceptions.vector_store import VectorStoreError
from domain.entities.chunk import Chunk
from domain.entities.document import Document, DocumentStatus
from domain.entities.embedding_metadata import EmbeddingMetadataInput
from domain.entities.vector_record import VectorRecord
from domain.interfaces.chunk_repository import IChunkRepository
from domain.interfaces.chunker import IChunker
from domain.interfaces.document_metadata_extractor import IDocumentMetadataExtractor
from domain.interfaces.document_parser import IDocumentParser
from domain.interfaces.document_repository import IDocumentRepository
from domain.interfaces.embedding_metadata_repository import IEmbeddingMetadataRepository
from domain.interfaces.embedding_service import IEmbeddingService
from domain.interfaces.unit_of_work import IUnitOfWork
from domain.interfaces.vector_store import IVectorStore


class DocumentIngestionPipeline:
    """Runs one already-uploaded Document through parse -> extract metadata ->
    chunk -> generate embeddings -> store vectors -> store metadata -> mark
    completed. Every step is a constructor-injected interface, so any single
    step (parser, chunker, embedding service, vector store, repositories) can
    be swapped without touching this orchestration logic."""

    def __init__(
        self,
        unit_of_work: IUnitOfWork,
        document_repository: IDocumentRepository,
        chunk_repository: IChunkRepository,
        embedding_metadata_repository: IEmbeddingMetadataRepository,
        parser: IDocumentParser,
        metadata_extractor: IDocumentMetadataExtractor,
        chunker: IChunker,
        embedding_service: IEmbeddingService,
        vector_store: IVectorStore,
        upload_dir: str,
        collection_name: str,
    ) -> None:
        self._unit_of_work = unit_of_work
        self._document_repository = document_repository
        self._chunk_repository = chunk_repository
        self._embedding_metadata_repository = embedding_metadata_repository
        self._parser = parser
        self._metadata_extractor = metadata_extractor
        self._chunker = chunker
        self._embedding_service = embedding_service
        self._vector_store = vector_store
        self._upload_dir = upload_dir
        self._collection_name = collection_name

    async def run(self, document: Document) -> None:
        await self._document_repository.update_status(document.id, DocumentStatus.PROCESSING)
        await self._unit_of_work.commit()

        inserted_vector_ids: list[str] = []
        try:
            content = await asyncio.to_thread(self._read_file, document)

            parsed = self._parser.parse(content, document.filename, document.file_type)

            extracted = self._metadata_extractor.extract(content, document.filename, document.file_type)
            await self._document_repository.update_extracted_metadata(
                document.id, language=extracted.language, total_pages=extracted.page_count
            )

            chunks = self._chunker.chunk(parsed)
            chunk_ids = [uuid.uuid4() for _ in chunks]

            embeddings = self._embedding_service.embed(chunks)

            vector_records = [
                VectorRecord(
                    id=str(chunk_id),
                    embedding=embedding.vector,
                    text=chunk.text,
                    metadata=self._build_vector_metadata(document, chunk),
                )
                for chunk_id, chunk, embedding in zip(chunk_ids, chunks, embeddings)
            ]
            self._vector_store.insert(vector_records)
            inserted_vector_ids = [record.id for record in vector_records]

            await self._chunk_repository.create_many(document.id, chunks, ids=chunk_ids)
            await self._embedding_metadata_repository.create_many(
                [
                    EmbeddingMetadataInput(
                        chunk_id=chunk_id,
                        vector_id=str(chunk_id),
                        collection_name=self._collection_name,
                        embedding_model=embedding.model,
                        embedding_dimension=len(embedding.vector),
                    )
                    for chunk_id, embedding in zip(chunk_ids, embeddings)
                ]
            )

            await self._document_repository.update_status(document.id, DocumentStatus.COMPLETED)
            await self._unit_of_work.commit()
        except Exception:
            await self._unit_of_work.rollback()
            if inserted_vector_ids:
                self._delete_vectors_best_effort(inserted_vector_ids)
            await self._document_repository.update_status(document.id, DocumentStatus.FAILED)
            await self._unit_of_work.commit()
            raise

    def _read_file(self, document: Document) -> bytes:
        extension = Path(document.filename).suffix.lower()
        path = Path(self._upload_dir) / f"{document.id}{extension}"
        return path.read_bytes()

    @staticmethod
    def _build_vector_metadata(document: Document, chunk: Chunk) -> dict[str, str | int]:
        return {
            "document_id": str(document.id),
            "unit": chunk.unit or "",
            "section": chunk.section or "",
            "heading": chunk.heading or "",
            "content_type": chunk.content_type,
            "page_start": chunk.page_start,
            "page_end": chunk.page_end,
            "token_count": chunk.token_count,
        }

    def _delete_vectors_best_effort(self, vector_ids: list[str]) -> None:
        try:
            self._vector_store.delete(vector_ids)
        except VectorStoreError:
            pass
