from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class ExtractedMetadata:
    filename: str
    document_type: str
    page_count: int
    title: str | None
    language: str | None
    created_at: datetime | None
