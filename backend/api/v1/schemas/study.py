import uuid

from pydantic import BaseModel, Field


class StudyQueryRequest(BaseModel):
    question: str = Field(min_length=1)
    # Optional explicit book scoping: retrieval is restricted to these
    # ingested documents (OR across ids). None/empty means search every book.
    document_ids: list[uuid.UUID] | None = None
    # Optional explicit subject scoping (OR across subjects, AND with
    # document_ids/content_type). Values come from GET /study/subjects.
    # None/empty means search every subject.
    subjects: list[str] | None = None


class StudyCitationResponse(BaseModel):
    chunk_id: str
    document_name: str
    unit: str | None
    section: str | None
    page: str

    model_config = {"from_attributes": True}


class StudyQueryResponse(BaseModel):
    answer: str
    citations: list[StudyCitationResponse]
    related_topics: list[str]
    confidence: float


class StudySubjectsResponse(BaseModel):
    """Distinct `subject` values present in the ingested corpus, sorted -
    the options for the Study page's subject selector."""

    subjects: list[str]
