import uuid

from domain.entities.chunk_record import ChunkRecord
from domain.entities.document import Document, DocumentSource, DocumentStatus
from services.knowledge_base.document_service import DocumentService
from services.knowledge_base.ingestion_progress import IngestionProgressReporter, progress_reporter


def test_report_get_clear_roundtrip():
    reporter = IngestionProgressReporter()
    document_id = uuid.uuid4()

    reporter.report(document_id, "embedding chunks", detail="embedded 100/600", percent=48)
    snapshot = reporter.get(document_id)
    assert snapshot is not None
    assert (snapshot.stage, snapshot.detail, snapshot.percent) == ("embedding chunks", "embedded 100/600", 48)

    reporter.report(document_id, "storing vectors", percent=88)  # later report replaces earlier
    assert reporter.get(document_id).stage == "storing vectors"

    reporter.clear(document_id)
    assert reporter.get(document_id) is None


def test_documents_are_tracked_independently():
    reporter = IngestionProgressReporter()
    first, second = uuid.uuid4(), uuid.uuid4()

    reporter.report(first, "parsing pages", percent=12)
    reporter.report(second, "embedding chunks", percent=60)

    assert reporter.get(first).stage == "parsing pages"
    assert reporter.get(second).stage == "embedding chunks"
    reporter.clear(first)
    assert reporter.get(first) is None
    assert reporter.get(second) is not None
    reporter.clear(second)


# --- DocumentService.get_progress merging the live snapshot ---

from datetime import UTC, datetime  # noqa: E402


class _FakeDocumentRepository:
    def __init__(self, status: DocumentStatus) -> None:
        self._status = status

    async def get_by_id(self, document_id):
        now = datetime.now(UTC)
        return Document(
            id=document_id, title="Book", filename="book.pdf", file_type="pdf",
            source=DocumentSource.UPLOAD, language="en", uploaded_at=now, updated_at=now,
            status=self._status, hash="h", total_pages=1,
        )


class _FakeChunkRepository:
    async def get_by_document_id(self, document_id):
        return [
            ChunkRecord(
                id=uuid.uuid4(), document_id=document_id, chunk_index=0, text="t", unit=None,
                section=None, heading=None, heading_path=(), content_type="concept",
                page_start=1, page_end=1, token_count=1, created_at=datetime.now(UTC),
            )
        ]


def _service(status: DocumentStatus) -> DocumentService:
    return DocumentService(
        document_repository=_FakeDocumentRepository(status),
        chunk_repository=_FakeChunkRepository(),
        vector_store=None,  # unused by get_progress
        unit_of_work=None,  # unused by get_progress
        upload_dir="unused",
    )


async def test_live_snapshot_overrides_coarse_percent_while_processing():
    document_id = uuid.uuid4()
    progress_reporter.report(document_id, "embedding chunks", detail="embedded 300/621", percent=62)
    try:
        progress = await _service(DocumentStatus.PROCESSING).get_progress(document_id)
    finally:
        progress_reporter.clear(document_id)

    assert progress.progress_percent == 62
    assert progress.stage == "embedding chunks"
    assert progress.detail == "embedded 300/621"
    assert progress.chunk_count == 1


async def test_processing_without_snapshot_falls_back_to_coarse_percent():
    progress = await _service(DocumentStatus.PROCESSING).get_progress(uuid.uuid4())

    assert progress.progress_percent == 50
    assert progress.stage is None
    assert progress.detail is None


async def test_terminal_status_ignores_any_leftover_snapshot():
    """A stale snapshot must never contradict completed/failed."""
    document_id = uuid.uuid4()
    progress_reporter.report(document_id, "embedding chunks", percent=62)
    try:
        progress = await _service(DocumentStatus.COMPLETED).get_progress(document_id)
    finally:
        progress_reporter.clear(document_id)

    assert progress.progress_percent == 100
    assert progress.stage is None
