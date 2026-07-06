import uuid
from dataclasses import dataclass
from datetime import datetime
from enum import Enum


class DocumentStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class DocumentSource(str, Enum):
    UPLOAD = "upload"
    NOTION = "notion"
    GOOGLE_DRIVE = "google_drive"
    WEB = "web"
    CURRENT_AFFAIRS = "current_affairs"


@dataclass(frozen=True, slots=True)
class Document:
    id: uuid.UUID
    title: str
    filename: str
    file_type: str
    source: DocumentSource
    language: str | None
    uploaded_at: datetime
    updated_at: datetime
    status: DocumentStatus
    hash: str
    total_pages: int | None
