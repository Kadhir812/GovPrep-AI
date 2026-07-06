import uuid

from agents.orchestrator.planner_calendar_sync_service import PlannerCalendarSyncService
from agents.orchestrator.recall_calendar_sync_service import RecallCalendarSyncService
from core.exceptions.google_calendar import GoogleCalendarNotConnectedError
from core.exceptions.planner import PlanNotFoundError
from domain.interfaces.daily_plan_repository import IDailyPlanRepository
from domain.interfaces.daily_statistic_repository import IDailyStatisticRepository
from domain.interfaces.monthly_plan_repository import IMonthlyPlanRepository
from domain.interfaces.recall_calendar_event_repository import IRecallCalendarEventRepository
from domain.interfaces.recall_schedule_repository import IRecallScheduleRepository
from domain.interfaces.revision_history_repository import IRevisionHistoryRepository
from domain.interfaces.study_plan_repository import IStudyPlanRepository
from domain.interfaces.study_progress_repository import IStudyProgressRepository
from domain.interfaces.study_session_repository import IStudySessionRepository
from domain.interfaces.topic_progress_repository import ITopicProgressRepository
from domain.interfaces.unit_of_work import IUnitOfWork
from domain.interfaces.weekly_plan_repository import IWeeklyPlanRepository


class PlanDeletionService:
    """Deletes a study plan and, with it, every trace of that user's study
    history: progress and recall have no plan_id of their own (study_progress/
    topic_progress/daily_statistics/study_sessions/recall_schedule/
    revision_history/recall_calendar_events all key only on user_id, not on
    a specific plan), so "delete this plan, no traces" can only mean wiping
    all of that user's progress and recall data, not something scoped to
    just this one plan. This is a deliberate, confirmed full-wipe scope, not
    an oversight.

    Google Calendar cleanup runs before the database deletes, and is
    best-effort: a user who disconnected Google Calendar after syncing must
    still be able to delete their own data, so GoogleCalendarNotConnectedError
    is swallowed here (the same "our own data always deletes; an external
    side effect is best-effort" posture ApprovalService.approve_and_sync's
    docstring already describes for the create path)."""

    def __init__(
        self,
        study_plan_repository: IStudyPlanRepository,
        daily_plan_repository: IDailyPlanRepository,
        weekly_plan_repository: IWeeklyPlanRepository,
        monthly_plan_repository: IMonthlyPlanRepository,
        study_progress_repository: IStudyProgressRepository,
        topic_progress_repository: ITopicProgressRepository,
        daily_statistic_repository: IDailyStatisticRepository,
        study_session_repository: IStudySessionRepository,
        recall_schedule_repository: IRecallScheduleRepository,
        revision_history_repository: IRevisionHistoryRepository,
        recall_calendar_event_repository: IRecallCalendarEventRepository,
        planner_calendar_sync_service: PlannerCalendarSyncService,
        recall_calendar_sync_service: RecallCalendarSyncService,
        unit_of_work: IUnitOfWork,
    ) -> None:
        self._study_plan_repository = study_plan_repository
        self._daily_plan_repository = daily_plan_repository
        self._weekly_plan_repository = weekly_plan_repository
        self._monthly_plan_repository = monthly_plan_repository
        self._study_progress_repository = study_progress_repository
        self._topic_progress_repository = topic_progress_repository
        self._daily_statistic_repository = daily_statistic_repository
        self._study_session_repository = study_session_repository
        self._recall_schedule_repository = recall_schedule_repository
        self._revision_history_repository = revision_history_repository
        self._recall_calendar_event_repository = recall_calendar_event_repository
        self._planner_calendar_sync_service = planner_calendar_sync_service
        self._recall_calendar_sync_service = recall_calendar_sync_service
        self._unit_of_work = unit_of_work

    async def delete(self, plan_id: uuid.UUID) -> None:
        plan = await self._study_plan_repository.get_by_id(plan_id)
        if plan is None:
            raise PlanNotFoundError(f"Study plan {plan_id} not found")
        user_id = plan.user_id

        try:
            await self._planner_calendar_sync_service.delete_events(plan_id)
        except GoogleCalendarNotConnectedError:
            pass
        try:
            await self._recall_calendar_sync_service.delete_events_for_user(user_id)
        except GoogleCalendarNotConnectedError:
            pass

        try:
            await self._daily_plan_repository.delete_by_study_plan_id(plan_id)
            await self._weekly_plan_repository.delete_by_study_plan_id(plan_id)
            await self._monthly_plan_repository.delete_by_study_plan_id(plan_id)
            await self._study_plan_repository.delete(plan_id)

            await self._study_progress_repository.delete_by_user(user_id)
            await self._topic_progress_repository.delete_by_user(user_id)
            await self._daily_statistic_repository.delete_by_user(user_id)
            await self._study_session_repository.delete_by_user(user_id)

            await self._recall_schedule_repository.delete_by_user(user_id)
            await self._revision_history_repository.delete_by_user(user_id)
            await self._recall_calendar_event_repository.delete_by_user_id(user_id)

            await self._unit_of_work.commit()
        except Exception:
            await self._unit_of_work.rollback()
            raise
