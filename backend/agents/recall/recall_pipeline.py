import dataclasses
import uuid
from datetime import date

from agents.recall.recall_service import RecallService
from domain.entities.recall_pipeline_result import RecallPipelineResult
from domain.interfaces.recall_schedule_repository import IRecallScheduleRepository
from domain.interfaces.revision_history_repository import IRevisionHistoryRepository
from domain.interfaces.study_session_repository import IStudySessionRepository
from domain.interfaces.unit_of_work import IUnitOfWork


class RecallPipeline:
    """Orchestrates the Recall Agent's full workflow: Load Data -> Calculate
    Trend -> Calculate Next Revision -> Save Schedule -> Return Result.
    Every step delegates to an already-built stage - the first three ARE
    RecallService.recommend() (which loads history/revisions/schedule, runs
    ForgettingTrendService, then RecallIntervalCalculator; see
    recall-service.md), and Save Schedule is IRecallScheduleRepository's
    create/update - this class only sequences them, the same "purely
    sequential method calls, no LangGraph" shape as every other pipeline in
    this codebase.

    Save Schedule is the write stage RecallService deliberately doesn't
    have: it upserts the (user, topic)'s recall_schedule row inside one
    IUnitOfWork transaction. What gets written is exactly what this run
    computed or observed:

    - next_revision   <- the recommendation's date
    - accuracy        <- 1 - forgetting_score (the rolling recency-weighted
                         retention - recall_schedule.accuracy's documented
                         "rolling current value" meaning)
    - last_revision   <- the latest revision's timestamp
    - last_studied    <- the latest memory event (later of last revision and
                         last study session - same definition recommend()
                         used for the gap)
    - confidence      <- the latest revision's self-report, else the stored
                         rolling value
    - missed_count / difficulty / status are NOT touched on update (create
      uses the column defaults): this pipeline observed a completed
      analysis, not a missed revision or a difficulty change, and writing
      fields it has no new information about would silently erase state
      some other flow owns.

    The save step re-reads revisions/sessions/schedule (recommend() loads
    them too but returns only its recommendation - its read-only contract
    is documented and kept). One extra round of three indexed SELECTs per
    run is the accepted price for not widening RecallService's interface."""

    def __init__(
        self,
        recall_service: RecallService,
        study_session_repository: IStudySessionRepository,
        revision_history_repository: IRevisionHistoryRepository,
        recall_schedule_repository: IRecallScheduleRepository,
        unit_of_work: IUnitOfWork,
    ) -> None:
        self._recall_service = recall_service
        self._study_session_repository = study_session_repository
        self._revision_history_repository = revision_history_repository
        self._recall_schedule_repository = recall_schedule_repository
        self._unit_of_work = unit_of_work

    async def run(
        self, user_id: uuid.UUID, topic_id: str, reference_date: date | None = None
    ) -> RecallPipelineResult:
        """Load Data -> Calculate Trend -> Calculate Next Revision (all via
        RecallService.recommend) -> Save Schedule -> Return Result."""
        recommendation = await self._recall_service.recommend(user_id, topic_id, reference_date)

        # recommend() raising on empty history guarantees revisions is non-empty here.
        revisions = await self._revision_history_repository.list_by_user_and_topic(user_id, topic_id)
        sessions = await self._study_session_repository.list_by_user_and_topic(user_id, topic_id)
        schedule = await self._recall_schedule_repository.get_by_user_and_topic(user_id, topic_id)

        latest_revision = max(revisions, key=lambda record: record.revised_at)
        last_memory_event = latest_revision.revised_at
        if sessions:
            last_memory_event = max(last_memory_event, max(s.studied_at for s in sessions))

        rolling_accuracy = 1.0 - recommendation.forgetting_trend.forgetting_score
        confidence = latest_revision.confidence
        if confidence is None and schedule is not None:
            confidence = schedule.confidence

        try:
            if schedule is None:
                saved = await self._recall_schedule_repository.create(
                    user_id=user_id,
                    topic_id=topic_id,
                    last_studied=last_memory_event,
                    next_revision=recommendation.next_revision_date,
                    last_revision=latest_revision.revised_at,
                    accuracy=rolling_accuracy,
                    confidence=confidence,
                )
            else:
                saved = await self._recall_schedule_repository.update(
                    dataclasses.replace(
                        schedule,
                        last_studied=last_memory_event,
                        last_revision=latest_revision.revised_at,
                        next_revision=recommendation.next_revision_date,
                        accuracy=rolling_accuracy,
                        confidence=confidence,
                    )
                )
            await self._unit_of_work.commit()
        except Exception:
            await self._unit_of_work.rollback()
            raise

        return RecallPipelineResult(recommendation=recommendation, schedule=saved)
