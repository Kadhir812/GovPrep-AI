import uuid
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class ChunkRecord:
    id: uuid.UUID
    document_id: uuid.UUID
    chunk_index: int
    text: str
    unit: str | None
    section: str | None
    heading: str | None
    heading_path: tuple[str, ...]
    content_type: str
    page_start: int
    page_end: int
    token_count: int
    created_at: datetime
