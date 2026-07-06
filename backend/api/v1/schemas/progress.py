import uuid
from datetime import date, datetime

from pydantic import BaseModel, Field

from api.v1.schemas.recall import StudySession


class StudyProgress(BaseModel):
    """Overall progress roll-up - mirrors a `study_progress` row (one per
    user, see progress-database.md). `completion` and `average_score` are
    fractions in [0, 1]; `average_score`/`last_studied` are None until a
    first score/study event exists."""

    id: uuid.UUID
    user_id: uuid.UUID
    study_hours: float = Field(ge=0.0)
    completion: float = Field(ge=0.0, le=1.0)
    average_score: float | None = Field(default=None, ge=0.0, le=1.0)
    last_studied: datetime | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class TopicProgress(BaseModel):
    """Per-topic progress - mirrors a `topic_progress` row (one per
    (user, topic)). `topic_id` is the same opaque topic label vocabulary as
    the recall schemas - no topics table exists."""

    id: uuid.UUID
    user_id: uuid.UUID
    topic_id: str = Field(min_length=1, max_length=255)
    study_hours: float = Field(ge=0.0)
    completion: float = Field(ge=0.0, le=1.0)
    average_score: float | None = Field(default=None, ge=0.0, le=1.0)
    last_studied: datetime | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class DailyStatistics(BaseModel):
    """One day's statistics - mirrors a `daily_statistics` row (one per
    (user, stat_date)). `average_score` is None for a study day with no
    scored assessment."""

    id: uuid.UUID
    user_id: uuid.UUID
    stat_date: date
    study_hours: float = Field(ge=0.0)
    average_score: float | None = Field(default=None, ge=0.0, le=1.0)
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ProgressSnapshotResponse(BaseModel):
    """GET /progress response: the overall roll-up plus every per-topic row.
    `overall` is None (with `topics` empty) for a user who has never
    recorded a study event - rows are created lazily by StudyTrackingService,
    so "no rows" means "hasn't studied yet", not a client error."""

    overall: StudyProgress | None
    topics: list[TopicProgress]


class UpdateStudyRequest(BaseModel):
    """POST /progress/study body. Constraints are data-validity bounds
    (negative hours / oversize topic labels are malformed, not policy), the
    same line the recall request schemas draw; StudyTrackingService's own
    validation (e.g. whitespace-only topic_id) remains the library-level
    source of truth and maps to 422 in the route."""

    topic_id: str = Field(min_length=1, max_length=255)
    study_hours: float = Field(ge=0.0)
    completed: bool = False
    studied_at: datetime | None = None


class UpdateScoreRequest(BaseModel):
    """PATCH /progress/score body. `score` is a fraction in [0, 1] (the
    progress tables' convention) and becomes the topic's rolling
    average_score."""

    topic_id: str = Field(min_length=1, max_length=255)
    score: float = Field(ge=0.0, le=1.0)


class SubjectCompletionResponse(BaseModel):
    """Mirrors domain.entities.progress_analytics.SubjectCompletion."""

    subject: str
    completion: float
    study_hours: float

    model_config = {"from_attributes": True}


class ProgressAnalyticsResponse(BaseModel):
    """Mirrors domain.entities.progress_analytics.ProgressAnalytics (see
    progress-analytics.md for each field's source and the None-over-
    fabricated-zero policy on average_score)."""

    overall_completion: float
    subject_completion: list[SubjectCompletionResponse]
    average_score: float | None
    strong_topics: list[str]
    weak_topics: list[str]
    study_hours: float

    model_config = {"from_attributes": True}


class StudyTrackingResponse(BaseModel):
    """Mirrors domain.entities.study_tracking_result.StudyTrackingResult."""

    session: StudySession
    topic_progress: TopicProgress
    overall_progress: StudyProgress

    model_config = {"from_attributes": True}


class UpdateStudyResponse(BaseModel):
    """POST /progress/study response - mirrors ProgressPipelineResult:
    the analytics snapshot after the update, alongside the tracking result
    that produced it."""

    tracking: StudyTrackingResponse
    analytics: ProgressAnalyticsResponse

    model_config = {"from_attributes": True}
