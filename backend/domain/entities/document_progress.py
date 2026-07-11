import uuid
from dataclasses import dataclass

from domain.entities.document import DocumentStatus


@dataclass(frozen=True, slots=True)
class DocumentProgress:
    document_id: uuid.UUID
    status: DocumentStatus
    progress_percent: int
    chunk_count: int
    stage: str | None = None
    """What the ingestion pipeline is doing right now ("parsing",
    "extracting tables", "embedding", ...) - present only while a run is
    live (see services/knowledge_base/ingestion_progress.py)."""
    detail: str | None = None
    """Human-readable specifics for the stage ("embedded 300/621, 120
    reused"), when the stage has any."""
