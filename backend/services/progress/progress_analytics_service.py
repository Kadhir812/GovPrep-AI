import uuid

from domain.entities.progress_analytics import ProgressAnalytics, SubjectCompletion
from domain.interfaces.study_progress_repository import IStudyProgressRepository
from domain.interfaces.topic_progress_repository import ITopicProgressRepository

# Same weak/strong semantics as the Test Agent's per-attempt analytics
# (agents/testmc/analytics/analytics_service.py: 50%/80%), expressed on the
# progress tables' [0, 1] fraction scale rather than its 0-100 percent scale
# (see progress-database.md: one fraction convention for all progress
# columns). The band in between lands in neither list.
WEAK_TOPIC_THRESHOLD = 0.5
STRONG_TOPIC_THRESHOLD = 0.8


class ProgressAnalyticsService:
    """Read-only analytics snapshot of one user's progress, computed from
    the current-state roll-up tables (study_progress, topic_progress) that
    StudyTrackingService maintains - never from the study_sessions event
    log, which is exactly what those roll-ups exist to avoid scanning. No
    database writes: no unit of work and no repository write methods
    anywhere in this service's dependency graph (same read-only posture as
    RecallService). No charts, no frontend - a plain data result.

    Field sources:
    - overall_completion / study_hours: the study_progress roll-up row,
      0.0 when the user has never recorded a study event (truthful zeros -
      no hours studied is a fact, unlike a fabricated score).
    - subject_completion: one entry per topic_progress row, in the
      repository's topic order. "Subject" carries the same opaque topic
      label vocabulary as topic_id everywhere else - the schema has no
      separate subject taxonomy (see progress-database.md).
    - average_score: unweighted mean of topic_progress.average_score across
      topics that have one; None when no tracked topic has a score yet
      (NULL-over-fabricated-zero policy). Nothing populates those per-topic
      scores yet - score tracking is a separate stage - so this reports
      None today, truthfully, rather than reaching around the roll-ups to
      re-aggregate the Test Agent's tables.
    - strong_topics / weak_topics: threshold on each scored topic's
      average_score; a topic with no score lands in neither list."""

    def __init__(
        self,
        study_progress_repository: IStudyProgressRepository,
        topic_progress_repository: ITopicProgressRepository,
    ) -> None:
        self._study_progress_repository = study_progress_repository
        self._topic_progress_repository = topic_progress_repository

    async def get_analytics(self, user_id: uuid.UUID) -> ProgressAnalytics:
        overall = await self._study_progress_repository.get_by_user(user_id)
        topics = await self._topic_progress_repository.list_by_user(user_id)

        scored = [topic for topic in topics if topic.average_score is not None]

        return ProgressAnalytics(
            overall_completion=overall.completion if overall else 0.0,
            subject_completion=tuple(
                SubjectCompletion(
                    subject=topic.topic_id,
                    completion=topic.completion,
                    study_hours=topic.study_hours,
                )
                for topic in topics
            ),
            average_score=(
                sum(topic.average_score for topic in scored) / len(scored) if scored else None
            ),
            strong_topics=tuple(
                topic.topic_id for topic in scored if topic.average_score >= STRONG_TOPIC_THRESHOLD
            ),
            weak_topics=tuple(
                topic.topic_id for topic in scored if topic.average_score < WEAK_TOPIC_THRESHOLD
            ),
            study_hours=overall.study_hours if overall else 0.0,
        )
