from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from agents.orchestrator.planner_calendar_sync_service import PlannerCalendarSyncService
from agents.orchestrator.recall_calendar_sync_service import RecallCalendarSyncService
from agents.planner.approval_service import ApprovalService
from agents.planner.planning.study_plan_generator import StudyPlanGenerator
from agents.recall.recall_pipeline import RecallPipeline
from agents.recall.recall_service import RecallService
from agents.recall.scheduling.recall_interval_calculator import RecallIntervalCalculator
from agents.recall.trend.forgetting_trend_service import ForgettingTrendService
from api.v1.dependencies.google_calendar import get_google_calendar_auth_service
from db.session import get_db
from mcp.google_calendar.calendar_client import GoogleCalendarClient
from mcp.google_calendar.calendar_service import GoogleCalendarService
from mcp.google_calendar.google_calendar_auth_service import GoogleCalendarAuthService
from repositories.postgres.daily_plan_repository import SqlAlchemyDailyPlanRepository
from repositories.postgres.monthly_plan_repository import SqlAlchemyMonthlyPlanRepository
from repositories.postgres.plan_status_repository import SqlAlchemyPlanStatusRepository
from repositories.postgres.planner_calendar_event_repository import SqlAlchemyPlannerCalendarEventRepository
from repositories.postgres.recall_calendar_event_repository import SqlAlchemyRecallCalendarEventRepository
from repositories.postgres.recall_schedule_repository import SqlAlchemyRecallScheduleRepository
from repositories.postgres.revision_history_repository import SqlAlchemyRevisionHistoryRepository
from repositories.postgres.study_plan_repository import SqlAlchemyStudyPlanRepository
from repositories.postgres.study_session_repository import SqlAlchemyStudySessionRepository
from repositories.postgres.unit_of_work import SqlAlchemyUnitOfWork
from repositories.postgres.weekly_plan_repository import SqlAlchemyWeeklyPlanRepository


def get_google_calendar_service(
    auth_service: Annotated[GoogleCalendarAuthService, Depends(get_google_calendar_auth_service)],
) -> GoogleCalendarService:
    """Composes the Calendar API v3 protocol client with the reused OAuth
    stage - the one collaborator every sync endpoint needs, built exactly
    the way google-calendar-events.md's own usage example does."""
    return GoogleCalendarService(auth_service=auth_service, calendar_client=GoogleCalendarClient())


def get_planner_calendar_sync_service(
    session: Annotated[AsyncSession, Depends(get_db)],
    calendar_service: Annotated[GoogleCalendarService, Depends(get_google_calendar_service)],
) -> PlannerCalendarSyncService:
    """Composes one Sync Plan request's collaborators: ApprovalService
    (unchanged - same composition as get_approval_service in
    dependencies/plans.py), SqlAlchemyDailyPlanRepository,
    SqlAlchemyPlannerCalendarEventRepository (this integration's own
    create-or-update-or-delete bookkeeping), and the reused Calendar
    service, all sharing the request's session."""
    daily_plan_repository = SqlAlchemyDailyPlanRepository(session)
    approval_service = ApprovalService(
        plan_generator=StudyPlanGenerator(),
        study_plan_repository=SqlAlchemyStudyPlanRepository(session),
        daily_plan_repository=daily_plan_repository,
        weekly_plan_repository=SqlAlchemyWeeklyPlanRepository(session),
        monthly_plan_repository=SqlAlchemyMonthlyPlanRepository(session),
        plan_status_repository=SqlAlchemyPlanStatusRepository(session),
        unit_of_work=SqlAlchemyUnitOfWork(session),
    )
    return PlannerCalendarSyncService(
        approval_service=approval_service,
        daily_plan_repository=daily_plan_repository,
        planner_calendar_event_repository=SqlAlchemyPlannerCalendarEventRepository(session),
        calendar_service=calendar_service,
        study_plan_repository=SqlAlchemyStudyPlanRepository(session),
    )


def get_recall_calendar_sync_service(
    session: Annotated[AsyncSession, Depends(get_db)],
    calendar_service: Annotated[GoogleCalendarService, Depends(get_google_calendar_service)],
) -> RecallCalendarSyncService:
    """Composes one Sync Recall request's collaborators: RecallPipeline
    (unchanged - same composition as get_recall_pipeline in
    dependencies/recall.py), SqlAlchemyRecallCalendarEventRepository, and
    the reused Calendar service, all sharing the request's session."""
    study_session_repository = SqlAlchemyStudySessionRepository(session)
    revision_history_repository = SqlAlchemyRevisionHistoryRepository(session)
    recall_schedule_repository = SqlAlchemyRecallScheduleRepository(session)

    recall_service = RecallService(
        study_session_repository=study_session_repository,
        revision_history_repository=revision_history_repository,
        recall_schedule_repository=recall_schedule_repository,
        trend_service=ForgettingTrendService(),
        interval_calculator=RecallIntervalCalculator(),
    )
    recall_pipeline = RecallPipeline(
        recall_service=recall_service,
        study_session_repository=study_session_repository,
        revision_history_repository=revision_history_repository,
        recall_schedule_repository=recall_schedule_repository,
        unit_of_work=SqlAlchemyUnitOfWork(session),
    )
    return RecallCalendarSyncService(
        recall_pipeline=recall_pipeline,
        recall_calendar_event_repository=SqlAlchemyRecallCalendarEventRepository(session),
        calendar_service=calendar_service,
    )
