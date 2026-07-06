import uuid

from pydantic import BaseModel, Field


class CreateTestRequest(BaseModel):
    chapter: str = Field(min_length=1)
    subject: str = Field(min_length=1)
    difficulty: str = Field(min_length=1)
    question_count: int = Field(gt=0)


class QuestionResponse(BaseModel):
    id: uuid.UUID
    question_text: str
    options: list[str] | None
    order_index: int

    model_config = {"from_attributes": True}


class CreateTestResponse(BaseModel):
    test_id: uuid.UUID
    title: str
    topic: str | None
    total_questions: int
    questions: list[QuestionResponse]


class StudentAnswerRequest(BaseModel):
    question_id: uuid.UUID
    answer_text: str = Field(min_length=1)


class SubmitTestRequest(BaseModel):
    student_answers: list[StudentAnswerRequest]


class SubmitTestResponse(BaseModel):
    attempt_id: uuid.UUID
    score: int
    correct: int
    wrong: int
    percentage: float


class ResultResponse(BaseModel):
    attempt_id: uuid.UUID
    score: int
    correct: int
    wrong: int
    percentage: float


class SyncTestProgressRequest(BaseModel):
    """POST /tests/attempts/{attempt_id}/sync-progress body. `chapter` is
    the same opaque topic_id label the test was generated for (see
    CreateTestRequest.chapter) - the caller already has it from the
    CreateTestResponse that started this attempt."""

    chapter: str = Field(min_length=1)


class DifficultyBreakdownResponse(BaseModel):
    difficulty: str
    total: int
    correct: int
    accuracy: float

    model_config = {"from_attributes": True}


class AnalyticsResponse(BaseModel):
    score: int
    accuracy: float
    weak_topics: list[str]
    strong_topics: list[str]
    difficulty_breakdown: list[DifficultyBreakdownResponse]
