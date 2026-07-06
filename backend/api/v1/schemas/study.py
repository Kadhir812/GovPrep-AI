from pydantic import BaseModel, Field


class StudyQueryRequest(BaseModel):
    question: str = Field(min_length=1)


class StudyCitationResponse(BaseModel):
    chunk_id: str
    document_name: str
    section: str | None
    page: str

    model_config = {"from_attributes": True}


class StudyQueryResponse(BaseModel):
    answer: str
    citations: list[StudyCitationResponse]
    related_topics: list[str]
    confidence: float
