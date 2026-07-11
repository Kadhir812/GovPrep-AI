import uuid
from datetime import datetime

from pydantic import BaseModel

from domain.entities.document import DocumentSource, DocumentStatus


class DocumentResponse(BaseModel):
    id: uuid.UUID
    title: str
    filename: str
    file_type: str
    source: DocumentSource
    status: DocumentStatus
    language: str | None
    total_pages: int | None
    hash: str
    uploaded_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class DocumentListResponse(BaseModel):
    items: list[DocumentResponse]
    total: int
    limit: int
    offset: int


class DocumentProgressResponse(BaseModel):
    document_id: uuid.UUID
    status: DocumentStatus
    progress_percent: int
    chunk_count: int
    # Live stage info while an ingestion/re-index run is active; None otherwise.
    stage: str | None = None
    detail: str | None = None

    model_config = {"from_attributes": True}
