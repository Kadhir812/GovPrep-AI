import uuid
from dataclasses import dataclass

from domain.entities.document import DocumentStatus


@dataclass(frozen=True, slots=True)
class DocumentProgress:
    document_id: uuid.UUID
    status: DocumentStatus
    progress_percent: int
    chunk_count: int
