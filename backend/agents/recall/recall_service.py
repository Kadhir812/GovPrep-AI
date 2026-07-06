import uuid
from datetime import date

from agents.recall.scheduling.recall_interval_calculator import RecallIntervalCalculator
from agents.recall.trend.forgetting_trend_service import ForgettingTrendService
from core.exceptions.recall import InsufficientRecallHistoryError
from domain.entities.recall_recommendation import RecallRecommendation
from domain.interfaces.recall_schedule_repository import IRecallScheduleRepository
from domain.interfaces.revision_history_repository import IRevisionHistoryRepository
from domain.interfaces.study_session_repository import IStudySessionRepository


class RecallService:
    """Read-only recall recommendation for one (user, topic): loads the
    study history, revision outcomes ("test scores"), and confidence from
    the recall tables, runs the forgetting-trend analysis and the interval
    algorithm, and returns the next revision date. **No database update** -
    no unit of work, no repository write methods anywhere in its dependency
    graph; persisting the recommendation into recall_schedule (and
    incrementing missed_count) is a deliberately separate, not-yet-built
    write stage.

    Workflow: load study sessions -> load revisions -> load schedule state
    -> ForgettingTrendService.analyze -> RecallIntervalCalculator.calculate
    -> RecallRecommendation. The two algorithms are injected as concrete
    classes, like StudyPlanGenerator in PlannerService - deterministic rule
    sets, not swappable strategy seams.

    How loaded data maps onto the interval algorithm's inputs:
    - accuracy = 1 - forgetting_score: the recency-weighted retention across
      the whole history (see recall-forgetting-trend.md), not just the last
      revision's score - this is where "use historical performance" happens.
    - confidence = the most recent revision's self-report, falling back to
      the schedule row's rolling value, else None (neutral).
    - difficulty / missed_revision_count come from the schedule row; a
      missing row means no misses have ever been tracked (0) and no
      difficulty label (None -> neutral).
    - days_since_last_revision is measured from the most recent *memory
      event* - the later of the last revision and the last study session:
      re-studying a topic restarts the gap being tested, so an old revision
      date alone would overstate how long the memory has been unrefreshed.

    A (user, topic) with no revision rows raises
    InsufficientRecallHistoryError: there is no performance to adapt to, and
    a fabricated neutral score would be indistinguishable from a real one -
    same policy as ForgettingTrendService's empty-history ValueError."""

    def __init__(
        self,
        study_session_repository: IStudySessionRepository,
        revision_history_repository: IRevisionHistoryRepository,
        recall_schedule_repository: IRecallScheduleRepository,
        trend_service: ForgettingTrendService,
        interval_calculator: RecallIntervalCalculator,
    ) -> None:
        self._study_session_repository = study_session_repository
        self._revision_history_repository = revision_history_repository
        self._recall_schedule_repository = recall_schedule_repository
        self._trend_service = trend_service
        self._interval_calculator = interval_calculator

    async def recommend(
        self, user_id: uuid.UUID, topic_id: str, reference_date: date | None = None
    ) -> RecallRecommendation:
        study_sessions = await self._study_session_repository.list_by_user_and_topic(user_id, topic_id)
        revisions = await self._revision_history_repository.list_by_user_and_topic(user_id, topic_id)
        schedule = await self._recall_schedule_repository.get_by_user_and_topic(user_id, topic_id)

        if not revisions:
            raise InsufficientRecallHistoryError(
                f"No revision history for user {user_id}, topic {topic_id!r} - cannot recommend a revision date"
            )

        trend = self._trend_service.analyze(revisions)

        latest_revision = max(revisions, key=lambda record: record.revised_at)
        confidence = latest_revision.confidence
        if confidence is None and schedule is not None:
            confidence = schedule.confidence

        last_memory_event = latest_revision.revised_at
        if study_sessions:
            latest_session = max(study_sessions, key=lambda record: record.studied_at)
            last_memory_event = max(last_memory_event, latest_session.studied_at)

        today = reference_date if reference_date is not None else date.today()
        days_since_last_revision = max(0, (today - last_memory_event.date()).days)

        interval = self._interval_calculator.calculate(
            accuracy=1.0 - trend.forgetting_score,
            confidence=confidence,
            difficulty=schedule.difficulty if schedule is not None else None,
            days_since_last_revision=days_since_last_revision,
            missed_revision_count=schedule.missed_count if schedule is not None else 0,
            reference_date=today,
        )

        return RecallRecommendation(
            next_revision_date=interval.next_revision_date,
            interval_days=interval.interval_days,
            forgetting_trend=trend,
        )
