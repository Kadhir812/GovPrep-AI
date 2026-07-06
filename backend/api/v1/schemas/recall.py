import uuid
from datetime import date, datetime

from pydantic import BaseModel, Field


class StudySession(BaseModel):
    """One study event - mirrors a `study_sessions` row
    (db/models/recall/study_session.py). `topic_id` is an opaque topic label
    (e.g. "8.1 Liberalism"), not a foreign key - see recall-database.md."""

    id: uuid.UUID
    user_id: uuid.UUID
    topic_id: str = Field(min_length=1, max_length=255)
    studied_at: datetime
    study_hours: float | None = Field(default=None, ge=0.0)
    created_at: datetime

    model_config = {"from_attributes": True}


class RevisionResult(BaseModel):
    """The outcome of one completed revision - mirrors a `revision_history`
    row. `accuracy` is the fraction of recall questions answered correctly
    in that revision; `confidence` is the user's optional self-report. Both
    are bounded to [0, 1] - a value outside that range is malformed data,
    not a policy call, so the bound lives here rather than in a service."""

    id: uuid.UUID
    user_id: uuid.UUID
    topic_id: str = Field(min_length=1, max_length=255)
    revised_at: datetime
    accuracy: float = Field(ge=0.0, le=1.0)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    created_at: datetime

    model_config = {"from_attributes": True}


class GenerateRecallRequest(BaseModel):
    topic_id: str = Field(min_length=1, max_length=255)


class UpdateConfidenceRequest(BaseModel):
    topic_id: str = Field(min_length=1, max_length=255)
    confidence: float = Field(ge=0.0, le=1.0)


class CompleteRevisionRequest(BaseModel):
    topic_id: str = Field(min_length=1, max_length=255)
    accuracy: float = Field(ge=0.0, le=1.0)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)


class ForgettingTrendResponse(BaseModel):
    forgetting_score: float
    trend: str

    model_config = {"from_attributes": True}


class RecallRecommendationResponse(BaseModel):
    next_revision_date: date
    interval_days: int
    forgetting_trend: ForgettingTrendResponse

    model_config = {"from_attributes": True}


class RecallSchedule(BaseModel):
    """Current spaced-repetition state for one (user, topic) - mirrors a
    `recall_schedule` row. `accuracy`/`confidence`/`difficulty` are None
    until the first revision produces them; `status` and `difficulty` are
    unconstrained strings whose vocabulary belongs to the future Recall
    service, matching the schema-level decision in recall-database.md."""

    id: uuid.UUID
    user_id: uuid.UUID
    topic_id: str = Field(min_length=1, max_length=255)
    last_studied: datetime
    last_revision: datetime | None = None
    next_revision: date
    accuracy: float | None = Field(default=None, ge=0.0, le=1.0)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    missed_count: int = Field(ge=0)
    difficulty: str | None = None
    status: str = Field(min_length=1, max_length=50)
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class RecallResultResponse(BaseModel):
    """Mirrors RecallPipelineResult: what was computed and the schedule row
    it was persisted into."""

    recommendation: RecallRecommendationResponse
    schedule: RecallSchedule

    model_config = {"from_attributes": True}


class CompleteRevisionResponse(BaseModel):
    """Mark Revision Complete's response: the revision row that was recorded
    plus the rescheduling it triggered."""

    revision: RevisionResult
    recommendation: RecallRecommendationResponse
    schedule: RecallSchedule
