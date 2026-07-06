import dataclasses
import uuid

from domain.entities.evaluation_result import EvaluationResult
from domain.entities.test_progress_sync_result import TestProgressSyncResult
from domain.interfaces.topic_progress_repository import ITopicProgressRepository


class TestProgressSyncService:
    """Bridges the Test Agent into Progress: after a test is evaluated,
    get-or-creates the (user, chapter) `topic_progress` row and sets its
    `average_score` to this attempt's percentage. Closes the
    "score-tracking is unbuilt" gap (see progress-analytics.md's known
    gaps) - before this class, `average_score`'s only writer was the
    manual `PATCH /progress/score` route.

    Composes two already-built, mutually-unaware stages rather than
    modifying either - `EvaluationService`/`AnalyticsService`
    (agents/testmc/) have no idea Progress exists, and
    `ITopicProgressRepository` has no idea a test was ever taken - the
    same composition-lives-in-one-place pattern as
    `PlannerCalendarSyncService`/`RecallCalendarSyncService`
    (agents/orchestrator/), this class's siblings.

    Not a rolling average: `average_score` is overwritten with this
    attempt's score, the same "caller decides the value, this just sets
    it" contract `PATCH /progress/score` already has - no averaging
    across attempts is computed here (a true weighted rolling average
    over test history remains an open gap, not solved by this class).

    Scale conversion, not a pass-through: `EvaluationResult.percentage` is
    `[0, 100]` (`agents/testmc/evaluation/evaluation_service.py`), but
    `topic_progress.average_score` is `[0, 1]` - `ProgressAnalyticsService`
    thresholds strong/weak at 0.8/0.5 on that fraction scale
    (progress-analytics.md). Writing the raw percentage would silently
    make every attempt read as "strong" once divided by 100 twice over
    downstream - this class divides by 100 once, here, so the two agents'
    differing scales never leak into each other.

    Uses the test's `chapter` as `topic_id` by the same opaque-string
    convention Recall/Progress already use for topic ids - no shared
    `topics` table exists to resolve one from the other."""

    def __init__(self, topic_progress_repository: ITopicProgressRepository) -> None:
        self._topic_progress_repository = topic_progress_repository

    async def sync(self, user_id: uuid.UUID, chapter: str, evaluation: EvaluationResult) -> TestProgressSyncResult:
        average_score = evaluation.percentage / 100
        existing = await self._topic_progress_repository.get_by_user_and_topic(user_id, chapter)

        if existing is None:
            topic_progress = await self._topic_progress_repository.create(
                user_id=user_id, topic_id=chapter, average_score=average_score
            )
            return TestProgressSyncResult(evaluation=evaluation, topic_progress=topic_progress, created=True)

        topic_progress = await self._topic_progress_repository.update(
            dataclasses.replace(existing, average_score=average_score)
        )
        return TestProgressSyncResult(evaluation=evaluation, topic_progress=topic_progress, created=False)
