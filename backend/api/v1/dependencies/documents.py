import logging
from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from core.config.settings import Settings, get_settings
from db.session import AsyncSessionLocal, get_db
from domain.entities.document import Document
from domain.interfaces.chunk_repository import IChunkRepository
from domain.interfaces.document_repository import IDocumentRepository
from domain.interfaces.embedding_metadata_repository import IEmbeddingMetadataRepository
from rag.chunking.recursive_chunker import RecursiveChunker
from rag.embeddings.contextual_embedding import ContextualEmbedTextBuilder
from rag.embeddings.embedding_service_factory import build_embedding_service
from rag.metadata.metadata_extractor import MetadataExtractor
from rag.parsing.document_parser import DocumentParser
from rag.parsing.tables.table_ingestion import build_default_table_ingestion
from repositories.chroma.chroma_vector_store import ChromaVectorStore
from repositories.postgres.chunk_repository import SqlAlchemyChunkRepository
from repositories.postgres.document_repository import SqlAlchemyDocumentRepository
from repositories.postgres.embedding_metadata_repository import SqlAlchemyEmbeddingMetadataRepository
from rag.retrieval.bm25_index_cache import invalidate_cached_bm25_index
from repositories.postgres.unit_of_work import SqlAlchemyUnitOfWork
from services.knowledge_base import reindex_guard
from services.knowledge_base.document_service import DocumentService
from services.knowledge_base.ingestion_pipeline import DocumentIngestionPipeline
from services.knowledge_base.subject_catalog import invalidate_cached_subjects
from services.knowledge_base.upload_service import UploadService

_logger = logging.getLogger(__name__)


def get_document_repository(session: Annotated[AsyncSession, Depends(get_db)]) -> IDocumentRepository:
    return SqlAlchemyDocumentRepository(session)


def get_chunk_repository(session: Annotated[AsyncSession, Depends(get_db)]) -> IChunkRepository:
    return SqlAlchemyChunkRepository(session)


def get_embedding_metadata_repository(
    session: Annotated[AsyncSession, Depends(get_db)],
) -> IEmbeddingMetadataRepository:
    return SqlAlchemyEmbeddingMetadataRepository(session)


def get_upload_service(
    document_repository: Annotated[IDocumentRepository, Depends(get_document_repository)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> UploadService:
    return UploadService(document_repository, settings)


def get_document_service(
    session: Annotated[AsyncSession, Depends(get_db)],
    document_repository: Annotated[IDocumentRepository, Depends(get_document_repository)],
    chunk_repository: Annotated[IChunkRepository, Depends(get_chunk_repository)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> DocumentService:
    return DocumentService(
        document_repository=document_repository,
        chunk_repository=chunk_repository,
        vector_store=ChromaVectorStore(
            persist_dir=settings.chroma_persist_dir,
            collection_name=settings.chroma_collection_name,
        ),
        unit_of_work=SqlAlchemyUnitOfWork(session),
        upload_dir=settings.upload_dir,
    )


def build_ingestion_pipeline(session: AsyncSession, settings: Settings) -> DocumentIngestionPipeline:
    """Composes one ingestion pipeline run's collaborators. Swapping any stage
    (e.g. a different chunker or vector store) only requires changing the
    construction here - DocumentIngestionPipeline itself only knows interfaces."""
    return DocumentIngestionPipeline(
        unit_of_work=SqlAlchemyUnitOfWork(session),
        document_repository=SqlAlchemyDocumentRepository(session),
        chunk_repository=SqlAlchemyChunkRepository(session),
        embedding_metadata_repository=SqlAlchemyEmbeddingMetadataRepository(session),
        parser=DocumentParser(),
        metadata_extractor=MetadataExtractor(),
        chunker=RecursiveChunker(),
        embed_text_builder=ContextualEmbedTextBuilder(),
        embedding_service=build_embedding_service(settings),
        vector_store=ChromaVectorStore(
            persist_dir=settings.chroma_persist_dir,
            collection_name=settings.chroma_collection_name,
        ),
        upload_dir=settings.upload_dir,
        collection_name=settings.chroma_collection_name,
        table_ingestion=build_default_table_ingestion() if settings.table_extraction_enabled else None,
    )


async def run_ingestion_pipeline(document: Document, settings: Settings) -> None:
    """Background-task entrypoint. Runs after the upload response has already
    been sent, so it cannot reuse the request's Depends(get_db) session (that
    session is closed by then) - it opens its own instead."""
    async with AsyncSessionLocal() as session:
        pipeline = build_ingestion_pipeline(session, settings)
        try:
            await pipeline.run(document)
        except Exception:
            _logger.exception("Ingestion failed for document %s", document.id)


async def run_reindex_pipeline(document: Document, settings: Settings) -> None:
    """Background-task entrypoint for POST /documents/{id}/reindex. Same
    session posture as run_ingestion_pipeline; the route has already reserved
    the document in reindex_guard, and this releases it whatever happens.
    After the run, the process-level BM25/subject-catalog caches are
    explicitly invalidated: they auto-rebuild only on a chunk-*count* change,
    which a re-index doesn't guarantee (same book can re-chunk to the same
    count with different content/metadata)."""
    try:
        async with AsyncSessionLocal() as session:
            pipeline = build_ingestion_pipeline(session, settings)
            try:
                await pipeline.run(document, replace_existing=True)
            except Exception:
                _logger.exception("Re-indexing failed for document %s", document.id)
    finally:
        invalidate_cached_bm25_index(settings.chroma_persist_dir, settings.chroma_collection_name)
        invalidate_cached_subjects(settings.chroma_persist_dir, settings.chroma_collection_name)
        reindex_guard.release(document.id)
