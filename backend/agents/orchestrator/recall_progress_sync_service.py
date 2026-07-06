import dataclasses

from domain.entities.recall_pipeline_result import RecallPipelineResult
from domain.entities.recall_progress_sync_result import RecallProgressSyncResult
from domain.interfaces.topic_progress_repository import ITopicProgressRepository


class RecallProgressSyncService:
    """Bridges the Recall Agent into Progress: after a recall schedule is
    (re)generated, get-or-creates the (user, topic) `topic_progress` row
    and sets its `average_score` to the schedule's rolling accuracy.
    Closes the Recall half of the "score-tracking is unbuilt" gap (see
    progress-analytics.md's known gaps) - `TestProgressSyncService`
    (agents/orchestrator/test_progress_sync_service.py) already closed
    the Test Agent half; this is Recall's, the same
    composition-lives-in-one-place pattern as that class and
    `PlannerCalendarSyncService`/`RecallCalendarSyncService`, its siblings
    in `agents/orchestrator/`.

    No scale conversion needed here, unlike `TestProgressSyncService`:
    `RecallScheduleRecord.accuracy` is already a `[0, 1]` rolling
    retention fraction (`1 - forgetting_score`, see recall-pipeline.md) -
    the same scale `topic_progress.average_score` and
    `ProgressAnalyticsService`'s 0.8/0.5 thresholds use.

    Does not calculate recall: takes an already-computed
    `RecallPipelineResult` and reads its schedule as-is - never imports
    `RecallService`, `ForgettingTrendService`, or
    `RecallIntervalCalculator` directly, the same "do not calculate
    recall" posture `RecallCalendarSyncService` already has.

    Not a rolling average: `average_score` is overwritten with this run's
    accuracy, the same "caller decides the value, this just sets it"
    contract `PATCH /progress/score` and `TestProgressSyncService`
    already have."""

    def __init__(self, topic_progress_repository: ITopicProgressRepository) -> None:
        self._topic_progress_repository = topic_progress_repository

    async def sync(self, recall_result: RecallPipelineResult) -> RecallProgressSyncResult:
        schedule = recall_result.schedule
        existing = await self._topic_progress_repository.get_by_user_and_topic(schedule.user_id, schedule.topic_id)

        if existing is None:
            topic_progress = await self._topic_progress_repository.create(
                user_id=schedule.user_id, topic_id=schedule.topic_id, average_score=schedule.accuracy
            )
            return RecallProgressSyncResult(recall_result=recall_result, topic_progress=topic_progress, created=True)

        topic_progress = await self._topic_progress_repository.update(
            dataclasses.replace(existing, average_score=schedule.accuracy)
        )
        return RecallProgressSyncResult(recall_result=recall_result, topic_progress=topic_progress, created=False)
