import uuid
from datetime import datetime

from domain.entities.progress_pipeline_result import ProgressPipelineResult
from services.progress.progress_analytics_service import ProgressAnalyticsService
from services.progress.study_tracking_service import StudyTrackingService


class ProgressPipeline:
    """Orchestrates the Progress Service's full workflow: Receive Update ->
    Update Progress -> Calculate Analytics -> Save -> Return Analytics.
    Every step delegates to an already-built stage - this class only
    sequences them, the same "purely sequential method calls, no LangGraph"
    shape as every other pipeline in this codebase.

    Update Progress and Save are one call, not two:
    StudyTrackingService.record_study() already appends the study_sessions
    row and rolls it into topic_progress/study_progress inside one
    IUnitOfWork transaction - splitting them here would re-open its
    transaction boundary or duplicate its logic (the same reasoning as
    TestPipeline's combined evaluate+store step and PlannerPipeline's
    combined generate+save). Calculate Analytics therefore runs AFTER the
    save, not before it as the workflow drawing orders the steps: analytics
    is a read-only snapshot of the roll-up tables
    (ProgressAnalyticsService, no writes of its own), so reading before
    the save would return pre-update numbers and make the returned
    analytics lie about the very event this run just recorded.

    Input validation is record_study()'s own (blank topic / negative
    hours raise ValueError before anything is written) and propagates
    unchanged - no second competing definition of a valid update here."""

    def __init__(
        self,
        study_tracking_service: StudyTrackingService,
        progress_analytics_service: ProgressAnalyticsService,
    ) -> None:
        self._study_tracking_service = study_tracking_service
        self._progress_analytics_service = progress_analytics_service

    async def run(
        self,
        user_id: uuid.UUID,
        topic_id: str,
        study_hours: float,
        completed: bool = False,
        studied_at: datetime | None = None,
    ) -> ProgressPipelineResult:
        """Receive Update -> Update Progress + Save (one atomic
        record_study call) -> Calculate Analytics -> Return Analytics."""
        tracking = await self._study_tracking_service.record_study(
            user_id=user_id,
            topic_id=topic_id,
            study_hours=study_hours,
            completed=completed,
            studied_at=studied_at,
        )
        analytics = await self._progress_analytics_service.get_analytics(user_id)
        return ProgressPipelineResult(tracking=tracking, analytics=analytics)
