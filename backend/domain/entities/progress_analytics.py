from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class SubjectCompletion:
    """Completion for one tracked subject/topic. `subject` carries the same
    opaque topic label vocabulary as topic_id everywhere else - the schema
    has no separate subject taxonomy (see progress-database.md), so the
    chapter/section label is the finest (and only) subject dimension that
    exists."""

    subject: str
    completion: float
    study_hours: float


@dataclass(frozen=True, slots=True)
class ProgressAnalytics:
    """ProgressAnalyticsService's output - one read-only snapshot of a
    user's progress. average_score is None when no tracked topic has a
    score yet (NULL-over-fabricated-zero policy); strong/weak topics use
    score thresholds, and a topic with no score lands in neither list."""

    overall_completion: float
    subject_completion: tuple[SubjectCompletion, ...]
    average_score: float | None
    strong_topics: tuple[str, ...]
    weak_topics: tuple[str, ...]
    study_hours: float
