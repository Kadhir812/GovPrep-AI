import asyncio
import logging
import uuid
from pathlib import Path

from core.exceptions.vector_store import VectorStoreError
from domain.entities.chunk import Chunk
from domain.entities.document import Document, DocumentStatus
from domain.entities.embedding import Embedding
from domain.entities.embedding_metadata import EmbeddingMetadataInput
from domain.entities.stored_embedding import StoredEmbedding
from domain.entities.vector_record import VectorRecord
from domain.interfaces.chunk_repository import IChunkRepository
from domain.interfaces.chunker import IChunker
from domain.interfaces.document_metadata_extractor import IDocumentMetadataExtractor
from domain.interfaces.document_parser import IDocumentParser
from domain.interfaces.document_repository import IDocumentRepository
from domain.interfaces.embed_text_builder import IEmbedTextBuilder
from domain.interfaces.embedding_metadata_repository import IEmbeddingMetadataRepository
from domain.interfaces.embedding_service import IEmbeddingService
from domain.interfaces.unit_of_work import IUnitOfWork
from domain.interfaces.vector_store import IVectorStore
from rag.parsing.tables.table_ingestion import TableIngestion
from services.knowledge_base.embedding_reuse import (
    EmbeddingReusePlan,
    embed_text_fingerprint,
    plan_embedding_reuse,
)
from services.knowledge_base.ingestion_progress import IngestionProgressReporter, progress_reporter

_logger = logging.getLogger(__name__)

# Chunks per embedding call when reporting progress: matches the OpenAI
# service's own internal batch size, so slicing here changes nothing about
# how many API requests are made - it only creates natural checkpoints to
# publish "embedded N/M" between, and (via asyncio.to_thread per slice)
# keeps the event loop free to serve those progress polls.
_EMBED_PROGRESS_BATCH = 100
# Percent waypoints the embedding stage interpolates between - embedding
# dominates a run's wall time, so it gets the widest band.
_EMBED_PERCENT_START = 40
_EMBED_PERCENT_END = 85


class DocumentIngestionPipeline:
    """Runs one already-uploaded Document through parse -> extract metadata ->
    chunk (text + dedicated table chunks) -> build contextual embed text ->
    generate embeddings -> store vectors -> store metadata -> mark completed.
    Every step is a constructor-injected interface/collaborator, so any
    single step (parser, chunker, table ingestion, embed-text builder,
    embedding service, vector store, repositories) can be swapped without
    touching this orchestration logic."""

    def __init__(
        self,
        unit_of_work: IUnitOfWork,
        document_repository: IDocumentRepository,
        chunk_repository: IChunkRepository,
        embedding_metadata_repository: IEmbeddingMetadataRepository,
        parser: IDocumentParser,
        metadata_extractor: IDocumentMetadataExtractor,
        chunker: IChunker,
        embed_text_builder: IEmbedTextBuilder,
        embedding_service: IEmbeddingService,
        vector_store: IVectorStore,
        upload_dir: str,
        collection_name: str,
        table_ingestion: TableIngestion | None = None,
        progress: IngestionProgressReporter | None = None,
    ) -> None:
        self._unit_of_work = unit_of_work
        self._document_repository = document_repository
        self._chunk_repository = chunk_repository
        self._embedding_metadata_repository = embedding_metadata_repository
        self._parser = parser
        self._metadata_extractor = metadata_extractor
        self._chunker = chunker
        self._embed_text_builder = embed_text_builder
        self._embedding_service = embedding_service
        self._vector_store = vector_store
        self._upload_dir = upload_dir
        self._collection_name = collection_name
        self._table_ingestion = table_ingestion
        self._progress = progress or progress_reporter

    async def run(self, document: Document, replace_existing: bool = False) -> None:
        """Ingest `document`. With `replace_existing=True` (re-indexing), the
        document's previous chunks/vectors are swapped for freshly built ones
        while its identity (id, filename, hash, uploaded_at) is untouched:

        - Nothing existing is modified until the new chunks and embeddings
          have been fully built - a failure before that point leaves the old,
          still-searchable data exactly as it was.
        - The Postgres swap (delete old chunk rows -> insert new ones -> mark
          completed) happens in ONE transaction; `embeddings_metadata` rows
          follow their chunk via the FK cascade. Old Chroma vectors are
          removed only after that commit, so retrieval never sees a document
          with no vectors at all - at worst it briefly sees old + new side by
          side.
        - Interrupts are healed, not fatal: any Chroma vector of this
          document whose id no longer exists in Postgres (leftover from a
          crash before/after the commit point) is deleted at the start of the
          next replace run, so re-running the re-index always converges."""
        await self._document_repository.update_status(document.id, DocumentStatus.PROCESSING)
        await self._unit_of_work.commit()

        inserted_vector_ids: list[str] = []
        try:
            previous_vector_ids: list[str] = []
            stored_embeddings: list[StoredEmbedding] = []
            if replace_existing:
                self._progress.report(document.id, "reconciling previous index", percent=5)
                # Fetched BEFORE healing: vectors orphaned by an interrupted
                # earlier run still carry valid embed-text fingerprints, so
                # their (already paid for) embeddings remain reusable even as
                # the heal step removes the records themselves.
                stored_embeddings = self._vector_store.get_stored_embeddings(str(document.id))
                previous_vector_ids = await self._heal_and_list_previous_vectors(document)

            self._progress.report(document.id, "reading file", percent=8)
            content = await asyncio.to_thread(self._read_file, document)

            self._progress.report(document.id, "parsing pages", percent=12)
            parsed = self._parser.parse(content, document.filename, document.file_type)

            self._progress.report(document.id, "extracting document metadata", percent=18)
            extracted = self._metadata_extractor.extract(content, document.filename, document.file_type)
            await self._document_repository.update_extracted_metadata(
                document.id, language=extracted.language, total_pages=extracted.page_count
            )

            self._progress.report(document.id, "chunking sections", percent=24)
            chunks = self._chunker.chunk(parsed)
            # Dedicated table chunks are additive: text chunks above are
            # untouched, and TableIngestion never raises (a table-extraction
            # failure yields zero table chunks, never a failed ingestion).
            if self._table_ingestion is not None and document.file_type == "pdf":
                self._progress.report(
                    document.id,
                    "extracting tables",
                    detail=f"{len(chunks)} text chunks ready; running Docling/Camelot on detected pages",
                    percent=30,
                )
                table_chunks = await asyncio.to_thread(
                    self._table_ingestion.build_table_chunks, content, parsed, len(chunks)
                )
                self._progress.report(
                    document.id, "extracting tables", detail=f"{len(table_chunks)} table chunk(s) extracted", percent=36
                )
                chunks = chunks + table_chunks
            self._progress.report(
                document.id, "building embedding inputs", detail=f"{len(chunks)} chunks total", percent=38
            )
            chunks = self._embed_text_builder.apply(document, chunks)
            chunk_ids = [uuid.uuid4() for _ in chunks]

            embeddings = await self._embed_with_reuse(document, chunks, stored_embeddings)

            self._progress.report(document.id, "storing vectors", detail=f"{len(chunks)} vectors", percent=88)
            vector_records = [
                VectorRecord(
                    id=str(chunk_id),
                    embedding=embedding.vector,
                    text=chunk.text,
                    metadata={
                        **self._build_vector_metadata(document, chunk),
                        # Fingerprint of the exact embedded string + producing
                        # model: what makes this vector reusable by a future
                        # re-index (see embedding_reuse.py).
                        "embed_text_hash": embed_text_fingerprint(chunk.embed_text),
                        "embedding_model": embedding.model,
                    },
                )
                for chunk_id, chunk, embedding in zip(chunk_ids, chunks, embeddings)
            ]
            self._vector_store.insert(vector_records)
            inserted_vector_ids = [record.id for record in vector_records]

            self._progress.report(
                document.id,
                "swapping database rows" if replace_existing else "saving chunks to database",
                percent=93,
            )
            if replace_existing:
                # Same transaction as the inserts below: the old rows and the
                # new rows swap atomically at the commit; embeddings_metadata
                # rows cascade with their chunks.
                await self._chunk_repository.delete_by_document_id(document.id)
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

            self._progress.report(document.id, "finalizing", percent=97)
            await self._document_repository.update_status(document.id, DocumentStatus.COMPLETED)
            await self._unit_of_work.commit()

            if previous_vector_ids:
                # Only after the commit: the swap is already durable, so the
                # old vectors are garbage now. Best-effort - a failure here
                # leaves orphans that the next replace run's heal step (or
                # this one, re-run) removes.
                self._delete_vectors_best_effort(previous_vector_ids)
        except Exception:
            await self._unit_of_work.rollback()
            if inserted_vector_ids:
                self._delete_vectors_best_effort(inserted_vector_ids)
            await self._document_repository.update_status(document.id, DocumentStatus.FAILED)
            await self._unit_of_work.commit()
            raise
        finally:
            # Terminal status (completed/failed) owns the story from here -
            # a stale "embedding 300/621" must never outlive the run.
            self._progress.clear(document.id)

    async def _embed_with_reuse(
        self, document: Document, chunks: list[Chunk], stored_embeddings: list[StoredEmbedding]
    ) -> list[Embedding]:
        """Embed the chunks, reusing stored vectors for any chunk whose
        embed-text fingerprint matches one already in the store (re-index
        diff detection - see embedding_reuse.py). With nothing stored (fresh
        ingestion, or a book last indexed before fingerprinting existed)
        every chunk is embedded, exactly as before.

        Embedding calls go out in slices via asyncio.to_thread: embedding
        dominates a run's wall time, and one monolithic synchronous call
        would freeze the event loop - progress polls couldn't even be
        answered during the stage that most needs them. Each slice publishes
        an "embedded N/M" progress update."""
        if stored_embeddings:
            plan = plan_embedding_reuse(chunks, stored_embeddings)
        else:
            plan = EmbeddingReusePlan(reused={}, positions_to_embed=list(range(len(chunks))))

        embeddings: list[Embedding | None] = [None] * len(chunks)
        for position, embedding in plan.reused.items():
            embeddings[position] = embedding

        to_embed = plan.positions_to_embed
        self._report_embedding_progress(document, embedded=0, to_embed_total=len(to_embed), reused=len(plan.reused))
        for start in range(0, len(to_embed), _EMBED_PROGRESS_BATCH):
            batch_positions = to_embed[start : start + _EMBED_PROGRESS_BATCH]
            fresh = await asyncio.to_thread(self._embedding_service.embed, [chunks[p] for p in batch_positions])
            for position, embedding in zip(batch_positions, fresh):
                embeddings[position] = embedding
            self._report_embedding_progress(
                document, embedded=start + len(batch_positions), to_embed_total=len(to_embed), reused=len(plan.reused)
            )

        if stored_embeddings:
            _logger.info(
                "re-index embedding reuse for %s: %d reused, %d embedded",
                document.id,
                len(plan.reused),
                len(to_embed),
            )
        return embeddings  # type: ignore[return-value]  # every position filled by construction

    def _report_embedding_progress(self, document: Document, embedded: int, to_embed_total: int, reused: int) -> None:
        fraction = embedded / to_embed_total if to_embed_total else 1.0
        percent = _EMBED_PERCENT_START + int((_EMBED_PERCENT_END - _EMBED_PERCENT_START) * fraction)
        detail = f"embedded {embedded}/{to_embed_total}"
        if reused:
            detail += f" ({reused} reused, no API cost)"
        self._progress.report(document.id, "embedding chunks", detail=detail, percent=percent)

    async def _heal_and_list_previous_vectors(self, document: Document) -> list[str]:
        """Reconcile Chroma against Postgres for this document before a
        replace run: vectors whose ids aren't in the chunks table are orphans
        from an interrupted earlier run - delete them now (idempotent, makes
        re-indexing resumable). What remains is the document's live vector
        set, to be removed after the new data commits."""
        stored_ids = self._vector_store.list_ids(str(document.id))
        chunk_records = await self._chunk_repository.get_by_document_id(document.id)
        live_ids = {str(record.id) for record in chunk_records}
        orphans = [vector_id for vector_id in stored_ids if vector_id not in live_ids]
        if orphans:
            self._delete_vectors_best_effort(orphans)
        return [vector_id for vector_id in stored_ids if vector_id in live_ids]

    def _read_file(self, document: Document) -> bytes:
        extension = Path(document.filename).suffix.lower()
        path = Path(self._upload_dir) / f"{document.id}{extension}"
        return path.read_bytes()

    @staticmethod
    def _build_vector_metadata(document: Document, chunk: Chunk) -> dict[str, str | int]:
        return {
            "document_id": str(document.id),
            # subject is guaranteed non-empty by assign_section_subjects()
            # (subject_rules.py); the fallback only covers a Chunk built
            # outside the real structuring path.
            "subject": chunk.subject or "general",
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
