"""Re-indexing (DocumentIngestionPipeline.run(replace_existing=True)):
atomic Postgres swap, orphan healing, old-vector cleanup only after commit,
failure leaving the previous data untouched, document identity preserved,
and the in-process concurrency guard. All collaborators are fakes recording
into one shared event log so ordering (the heart of the atomicity story)
can be asserted directly."""

import uuid
from datetime import UTC, datetime

import pytest

from domain.entities.chunk import Chunk
from domain.entities.chunk_record import ChunkRecord
from domain.entities.document import Document, DocumentSource, DocumentStatus
from domain.entities.embedding import Embedding
from domain.entities.extracted_metadata import ExtractedMetadata
from domain.entities.parsed_document import DocumentMetadata, ParsedDocument, ParsedPage
from domain.entities.stored_embedding import StoredEmbedding
from domain.entities.vector_record import VectorRecord
from domain.interfaces.vector_store import IVectorStore
from services.knowledge_base import reindex_guard
from services.knowledge_base.embedding_reuse import embed_text_fingerprint
from services.knowledge_base.ingestion_pipeline import DocumentIngestionPipeline

_DOC_ID = uuid.UUID("11111111-1111-1111-1111-111111111111")


def _document() -> Document:
    now = datetime.now(UTC)
    return Document(
        id=_DOC_ID, title="Book", filename="Class_11_Political_Science.pdf", file_type="pdf",
        source=DocumentSource.UPLOAD, language="en", uploaded_at=now, updated_at=now,
        status=DocumentStatus.COMPLETED, hash="original-hash", total_pages=1,
    )


def _chunk(index: int = 0) -> Chunk:
    return Chunk(
        index=index, text=f"chunk {index} text", embed_text=f"chunk {index} text", unit=None, section=None,
        heading=None, heading_path=(), content_type="concept", page_start=1, page_end=1,
        token_count=3, subject="political science",
    )


def _chunk_record(record_id: uuid.UUID) -> ChunkRecord:
    return ChunkRecord(
        id=record_id, document_id=_DOC_ID, chunk_index=0, text="old", unit=None, section=None,
        heading=None, heading_path=(), content_type="concept", page_start=1, page_end=1,
        token_count=1, created_at=datetime.now(UTC),
    )


class _FakeUnitOfWork:
    def __init__(self, events: list[str]) -> None:
        self._events = events
        self.rollbacks = 0

    async def commit(self) -> None:
        self._events.append("commit")

    async def rollback(self) -> None:
        self.rollbacks += 1
        self._events.append("rollback")


class _FakeDocumentRepository:
    def __init__(self, events: list[str]) -> None:
        self._events = events
        self.statuses: list[DocumentStatus] = []

    async def update_status(self, document_id: uuid.UUID, status: DocumentStatus) -> None:
        self.statuses.append(status)
        self._events.append(f"status:{status.value}")

    async def update_extracted_metadata(self, document_id, language, total_pages) -> None:
        self._events.append("extracted_metadata")


class _FakeChunkRepository:
    def __init__(self, events: list[str], existing: list[ChunkRecord]) -> None:
        self._events = events
        self.existing = list(existing)
        self.created_ids: list[uuid.UUID] = []

    async def create_many(self, document_id, chunks, ids=None):
        self._events.append("chunks:create")
        self.created_ids = list(ids or [])
        return []

    async def get_by_document_id(self, document_id):
        return list(self.existing)

    async def delete_by_document_id(self, document_id):
        self._events.append("chunks:delete_old")


class _FakeEmbeddingMetadataRepository:
    def __init__(self, events: list[str], fail: bool = False) -> None:
        self._events = events
        self._fail = fail

    async def create_many(self, records):
        if self._fail:
            raise RuntimeError("postgres write failed")
        self._events.append("embedding_metadata:create")
        return []


class _FakeVectorStore(IVectorStore):
    def __init__(self, events: list[str], preexisting: list[VectorRecord] | None = None) -> None:
        self._events = events
        self.records: dict[str, VectorRecord] = {record.id: record for record in (preexisting or [])}
        self.deleted_batches: list[list[str]] = []

    def insert(self, records: list[VectorRecord]) -> None:
        self._events.append("vectors:insert")
        for record in records:
            self.records[record.id] = record

    def update(self, records: list[VectorRecord]) -> None:
        raise NotImplementedError

    def delete(self, ids: list[str]) -> None:
        self._events.append(f"vectors:delete:{sorted(ids)}")
        self.deleted_batches.append(sorted(ids))
        for vector_id in ids:
            self.records.pop(vector_id, None)

    def list_ids(self, document_id: str) -> list[str]:
        return sorted(
            record_id
            for record_id, record in self.records.items()
            if record.metadata.get("document_id") == document_id
        )

    def get_stored_embeddings(self, document_id: str) -> list[StoredEmbedding]:
        return [
            StoredEmbedding(
                vector_id=record.id,
                embed_text_hash=str(record.metadata.get("embed_text_hash", "")),
                embedding=list(record.embedding),
                embedding_model=str(record.metadata.get("embedding_model", "")),
            )
            for record in self.records.values()
            if record.metadata.get("document_id") == document_id
        ]


class _FakeParser:
    def parse(self, content, filename, file_type):
        return ParsedDocument(
            metadata=DocumentMetadata(filename=filename, file_type=file_type, total_pages=1),
            pages=[ParsedPage(number=1, text="text", headings=[])],
        )


class _FakeMetadataExtractor:
    def extract(self, content, filename, file_type):
        return ExtractedMetadata(
            filename=filename, document_type=file_type, page_count=1, title=None, language="en", created_at=None
        )


class _FakeChunker:
    def chunk(self, parsed):
        return [_chunk()]


class _PassthroughEmbedTextBuilder:
    def apply(self, document, chunks):
        return chunks


class _FakeEmbeddingService:
    def __init__(self, fail: bool = False) -> None:
        self._fail = fail
        self.embedded_chunks: list[Chunk] = []

    def embed(self, chunks):
        if self._fail:
            raise RuntimeError("embedding provider down")
        self.embedded_chunks.extend(chunks)
        return [Embedding(chunk_index=chunk.index, vector=[0.1], model="fake") for chunk in chunks]

    def embed_query(self, text):
        return [0.1]


class _RecordingProgress:
    """Same surface as IngestionProgressReporter, recording every call."""

    def __init__(self) -> None:
        self.reports: list[tuple[str, str, int]] = []
        self.cleared: list[uuid.UUID] = []

    def report(self, document_id, stage, detail="", percent=0):
        self.reports.append((stage, detail, percent))

    def get(self, document_id):
        return None

    def clear(self, document_id):
        self.cleared.append(document_id)


def _old_vector(vector_id: str) -> VectorRecord:
    return VectorRecord(id=vector_id, embedding=[0.5], text="old", metadata={"document_id": str(_DOC_ID)})


def _build_pipeline(
    tmp_path,
    events: list[str],
    existing_chunk_records: list[ChunkRecord],
    preexisting_vectors: list[VectorRecord],
    embedding_fails: bool = False,
    metadata_write_fails: bool = False,
    progress: _RecordingProgress | None = None,
):
    (tmp_path / f"{_DOC_ID}.pdf").write_bytes(b"%PDF-fake")
    unit_of_work = _FakeUnitOfWork(events)
    document_repository = _FakeDocumentRepository(events)
    chunk_repository = _FakeChunkRepository(events, existing_chunk_records)
    vector_store = _FakeVectorStore(events, preexisting_vectors)
    embedding_service = _FakeEmbeddingService(fail=embedding_fails)
    pipeline = DocumentIngestionPipeline(
        unit_of_work=unit_of_work,
        document_repository=document_repository,
        chunk_repository=chunk_repository,
        embedding_metadata_repository=_FakeEmbeddingMetadataRepository(events, fail=metadata_write_fails),
        parser=_FakeParser(),
        metadata_extractor=_FakeMetadataExtractor(),
        chunker=_FakeChunker(),
        embed_text_builder=_PassthroughEmbedTextBuilder(),
        embedding_service=embedding_service,
        vector_store=vector_store,
        upload_dir=str(tmp_path),
        collection_name="test_collection",
        progress=progress,
    )
    return pipeline, unit_of_work, document_repository, chunk_repository, vector_store, embedding_service


async def test_replace_swaps_postgres_rows_atomically_and_deletes_old_vectors_after_commit(tmp_path):
    old_id = uuid.uuid4()
    events: list[str] = []
    pipeline, _, document_repository, chunk_repository, vector_store, _embed = _build_pipeline(
        tmp_path, events, [_chunk_record(old_id)], [_old_vector(str(old_id))]
    )

    await pipeline.run(_document(), replace_existing=True)

    # Postgres swap: old delete and new create both happen before the final
    # commit (one transaction), and only after the new vectors are inserted.
    assert events.index("vectors:insert") < events.index("chunks:delete_old")
    assert events.index("chunks:delete_old") < events.index("chunks:create")
    final_commit = len(events) - 1 - events[::-1].index("commit")
    assert events.index("chunks:create") < final_commit
    # Old vectors are removed only AFTER the durable commit.
    old_delete = events.index(f"vectors:delete:{[str(old_id)]}")
    assert old_delete > final_commit
    # New vectors live, old gone, statuses processing -> completed.
    assert set(vector_store.records) == {str(chunk_id) for chunk_id in chunk_repository.created_ids}
    assert document_repository.statuses == [DocumentStatus.PROCESSING, DocumentStatus.COMPLETED]


async def test_failure_before_any_write_leaves_old_data_fully_intact(tmp_path):
    """Embedding provider down: the old chunks/vectors must remain exactly as
    they were - the document stays searchable with its previous data."""
    old_id = uuid.uuid4()
    events: list[str] = []
    pipeline, unit_of_work, document_repository, _, vector_store, _embed = _build_pipeline(
        tmp_path, events, [_chunk_record(old_id)], [_old_vector(str(old_id))], embedding_fails=True
    )

    with pytest.raises(RuntimeError):
        await pipeline.run(_document(), replace_existing=True)

    assert str(old_id) in vector_store.records  # old vector untouched
    assert "chunks:delete_old" not in events  # old rows never targeted
    assert "vectors:insert" not in events
    assert document_repository.statuses[-1] == DocumentStatus.FAILED


async def test_postgres_failure_rolls_back_and_compensates_new_vectors_keeping_old(tmp_path):
    """Failure after the new vectors are inserted but before the commit: the
    transaction rolls back (old rows survive in a real DB), the just-inserted
    new vectors are compensated away, and the old vectors are never deleted."""
    old_id = uuid.uuid4()
    events: list[str] = []
    pipeline, unit_of_work, _, chunk_repository, vector_store, _embed = _build_pipeline(
        tmp_path, events, [_chunk_record(old_id)], [_old_vector(str(old_id))], metadata_write_fails=True
    )

    with pytest.raises(RuntimeError):
        await pipeline.run(_document(), replace_existing=True)

    assert unit_of_work.rollbacks == 1
    assert str(old_id) in vector_store.records  # old vector survived
    new_ids = {str(chunk_id) for chunk_id in chunk_repository.created_ids}
    assert new_ids and not (new_ids & set(vector_store.records))  # new vectors compensated away


async def test_orphan_vectors_from_an_interrupted_run_are_healed_first(tmp_path):
    """Resumability: a vector in Chroma with no matching Postgres chunk row
    (leftover from a crash) is deleted at the start of the next replace run -
    re-running a re-index always converges to a consistent state."""
    live_id = uuid.uuid4()
    events: list[str] = []
    pipeline, _, _, _, vector_store, _embed = _build_pipeline(
        tmp_path,
        events,
        [_chunk_record(live_id)],
        [_old_vector(str(live_id)), _old_vector("orphan-from-crash")],
    )

    await pipeline.run(_document(), replace_existing=True)

    orphan_heal = events.index("vectors:delete:['orphan-from-crash']")
    assert orphan_heal < events.index("vectors:insert")  # healed before any new writes
    assert "orphan-from-crash" not in vector_store.records
    assert str(live_id) not in vector_store.records  # live old vector swapped out too


async def test_plain_ingestion_run_is_unchanged_by_the_replace_machinery(tmp_path):
    events: list[str] = []
    pipeline, _, _, _, _, _embed = _build_pipeline(tmp_path, events, [], [])

    await pipeline.run(_document())

    assert "chunks:delete_old" not in events
    assert not any(event.startswith("vectors:delete") for event in events)


async def test_replace_preserves_document_identity(tmp_path):
    """Only status/extracted metadata are written on the documents row -
    id, filename, hash, and uploaded_at are never touched, preserving upload
    history."""
    events: list[str] = []
    pipeline, _, document_repository, _, _, _embed = _build_pipeline(tmp_path, events, [], [])
    document = _document()

    await pipeline.run(document, replace_existing=True)

    document_events = [event for event in events if event.startswith(("status:", "extracted_metadata"))]
    assert document_events == ["status:processing", "extracted_metadata", "status:completed"]


async def test_replace_reuses_stored_embedding_for_unchanged_chunk(tmp_path):
    """Diff detection: the fake chunker reproduces the same embed_text the
    stored vector was fingerprinted with, so the re-index must make ZERO
    embedding calls and carry the stored vector + model forward into the new
    record."""
    old_id = uuid.uuid4()
    unchanged = VectorRecord(
        id=str(old_id),
        embedding=[0.7, 0.8],
        text="chunk 0 text",
        metadata={
            "document_id": str(_DOC_ID),
            "embed_text_hash": embed_text_fingerprint("chunk 0 text"),  # matches _FakeChunker's output
            "embedding_model": "text-embedding-3-large",
        },
    )
    events: list[str] = []
    pipeline, _, _, chunk_repository, vector_store, embedding_service = _build_pipeline(
        tmp_path, events, [_chunk_record(old_id)], [unchanged]
    )

    await pipeline.run(_document(), replace_existing=True)

    assert embedding_service.embedded_chunks == []  # no OpenAI call at all
    [new_id] = [str(chunk_id) for chunk_id in chunk_repository.created_ids]
    new_record = vector_store.records[new_id]
    assert new_record.embedding == [0.7, 0.8]  # stored vector carried forward
    assert new_record.metadata["embedding_model"] == "text-embedding-3-large"  # honest provenance
    assert new_record.metadata["embed_text_hash"] == embed_text_fingerprint("chunk 0 text")
    assert str(old_id) not in vector_store.records  # swap still happened


async def test_replace_reembeds_when_stored_vector_has_no_fingerprint(tmp_path):
    """A book last indexed before fingerprinting existed: nothing matches,
    every chunk is embedded, and the new records get fingerprints - the NEXT
    re-index is the one that becomes cheap."""
    old_id = uuid.uuid4()
    events: list[str] = []
    pipeline, _, _, chunk_repository, vector_store, embedding_service = _build_pipeline(
        tmp_path, events, [_chunk_record(old_id)], [_old_vector(str(old_id))]  # legacy: no hash
    )

    await pipeline.run(_document(), replace_existing=True)

    assert len(embedding_service.embedded_chunks) == 1  # full price this time
    [new_id] = [str(chunk_id) for chunk_id in chunk_repository.created_ids]
    assert vector_store.records[new_id].metadata["embed_text_hash"] == embed_text_fingerprint("chunk 0 text")


async def test_fresh_ingestion_stamps_fingerprints_but_never_fetches_stored_embeddings(tmp_path):
    events: list[str] = []
    pipeline, _, _, chunk_repository, vector_store, embedding_service = _build_pipeline(tmp_path, events, [], [])

    await pipeline.run(_document())

    assert len(embedding_service.embedded_chunks) == 1
    [new_id] = [str(chunk_id) for chunk_id in chunk_repository.created_ids]
    assert vector_store.records[new_id].metadata["embed_text_hash"] == embed_text_fingerprint("chunk 0 text")
    assert vector_store.records[new_id].metadata["embedding_model"] == "fake"


async def test_replace_run_reports_stages_in_order_and_clears_at_the_end(tmp_path):
    progress = _RecordingProgress()
    events: list[str] = []
    pipeline, _, _, _, _, _embed = _build_pipeline(tmp_path, events, [], [], progress=progress)

    await pipeline.run(_document(), replace_existing=True)

    stages = [stage for stage, _, _ in progress.reports]
    # Stage story, in order (embedding appears at least twice: 0/N then N/N).
    expected_order = [
        "reconciling previous index",
        "reading file",
        "parsing pages",
        "extracting document metadata",
        "chunking sections",
        "building embedding inputs",
        "embedding chunks",
        "storing vectors",
        "swapping database rows",
        "finalizing",
    ]
    positions = [stages.index(stage) for stage in expected_order]
    assert positions == sorted(positions)
    percents = [percent for _, _, percent in progress.reports]
    assert percents == sorted(percents)  # progress only ever moves forward
    assert progress.cleared == [_DOC_ID]  # no stale stage outlives the run


async def test_failed_run_still_clears_its_progress_snapshot(tmp_path):
    progress = _RecordingProgress()
    events: list[str] = []
    pipeline, _, _, _, _, _embed = _build_pipeline(tmp_path, events, [], [], embedding_fails=True, progress=progress)

    with pytest.raises(RuntimeError):
        await pipeline.run(_document(), replace_existing=True)

    assert progress.cleared == [_DOC_ID]


async def test_embedding_progress_detail_reports_reuse(tmp_path):
    old_id = uuid.uuid4()
    unchanged = VectorRecord(
        id=str(old_id),
        embedding=[0.7, 0.8],
        text="chunk 0 text",
        metadata={
            "document_id": str(_DOC_ID),
            "embed_text_hash": embed_text_fingerprint("chunk 0 text"),
            "embedding_model": "text-embedding-3-large",
        },
    )
    progress = _RecordingProgress()
    events: list[str] = []
    pipeline, _, _, _, _, _embed = _build_pipeline(
        tmp_path, events, [_chunk_record(old_id)], [unchanged], progress=progress
    )

    await pipeline.run(_document(), replace_existing=True)

    embedding_details = [detail for stage, detail, _ in progress.reports if stage == "embedding chunks"]
    assert embedding_details == ["embedded 0/0 (1 reused, no API cost)"]


def test_reindex_guard_blocks_concurrent_reindex_of_same_document():
    document_id = uuid.uuid4()
    try:
        assert reindex_guard.try_acquire(document_id) is True
        assert reindex_guard.try_acquire(document_id) is False  # second caller blocked
        assert reindex_guard.is_inflight(document_id) is True
    finally:
        reindex_guard.release(document_id)
    assert reindex_guard.is_inflight(document_id) is False
    assert reindex_guard.try_acquire(document_id) is True  # released -> acquirable again
    reindex_guard.release(document_id)


def test_reindex_guard_is_per_document():
    first, second = uuid.uuid4(), uuid.uuid4()
    try:
        assert reindex_guard.try_acquire(first) is True
        assert reindex_guard.try_acquire(second) is True  # different document unaffected
    finally:
        reindex_guard.release(first)
        reindex_guard.release(second)
