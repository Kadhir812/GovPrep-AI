from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from agents.orchestrator.planner_calendar_sync_service import PlannerCalendarSyncService
from agents.orchestrator.recall_calendar_sync_service import RecallCalendarSyncService
from agents.planner.approval_service import ApprovalService
from agents.planner.plan_deletion_service import PlanDeletionService
from agents.planner.planner_pipeline import PlannerPipeline
from agents.planner.planner_service import PlannerService
from agents.planner.planning.study_plan_generator import StudyPlanGenerator
from agents.planner.validation.plan_input_validator import PlanInputValidator
from api.v1.dependencies.calendar import get_planner_calendar_sync_service, get_recall_calendar_sync_service
from db.session import get_db
from domain.interfaces.study_plan_repository import IStudyPlanRepository
from repositories.postgres.daily_plan_repository import SqlAlchemyDailyPlanRepository
from repositories.postgres.daily_statistic_repository import SqlAlchemyDailyStatisticRepository
from repositories.postgres.monthly_plan_repository import SqlAlchemyMonthlyPlanRepository
from repositories.postgres.plan_status_repository import SqlAlchemyPlanStatusRepository
from repositories.postgres.recall_calendar_event_repository import SqlAlchemyRecallCalendarEventRepository
from repositories.postgres.recall_schedule_repository import SqlAlchemyRecallScheduleRepository
from repositories.postgres.revision_history_repository import SqlAlchemyRevisionHistoryRepository
from repositories.postgres.study_plan_repository import SqlAlchemyStudyPlanRepository
from repositories.postgres.study_progress_repository import SqlAlchemyStudyProgressRepository
from repositories.postgres.study_session_repository import SqlAlchemyStudySessionRepository
from repositories.postgres.topic_progress_repository import SqlAlchemyTopicProgressRepository
from repositories.postgres.unit_of_work import SqlAlchemyUnitOfWork
from repositories.postgres.weekly_plan_repository import SqlAlchemyWeeklyPlanRepository


def get_study_plan_repository(session: Annotated[AsyncSession, Depends(get_db)]) -> IStudyPlanRepository:
    return SqlAlchemyStudyPlanRepository(session)


def get_planner_pipeline(session: Annotated[AsyncSession, Depends(get_db)]) -> PlannerPipeline:
    """Composes one plan-creation request's collaborators: the validator and
    PlannerService (generator + the five planner repositories + unit of
    work), all sharing the request's session - swapping any stage only
    requires changing the construction here."""
    planner_service = PlannerService(
        plan_generator=StudyPlanGenerator(),
        study_plan_repository=SqlAlchemyStudyPlanRepository(session),
        daily_plan_repository=SqlAlchemyDailyPlanRepository(session),
        weekly_plan_repository=SqlAlchemyWeeklyPlanRepository(session),
        monthly_plan_repository=SqlAlchemyMonthlyPlanRepository(session),
        plan_status_repository=SqlAlchemyPlanStatusRepository(session),
        unit_of_work=SqlAlchemyUnitOfWork(session),
    )
    return PlannerPipeline(input_validator=PlanInputValidator(), planner_service=planner_service)


def get_approval_service(session: Annotated[AsyncSession, Depends(get_db)]) -> ApprovalService:
    return ApprovalService(
        plan_generator=StudyPlanGenerator(),
        study_plan_repository=SqlAlchemyStudyPlanRepository(session),
        daily_plan_repository=SqlAlchemyDailyPlanRepository(session),
        weekly_plan_repository=SqlAlchemyWeeklyPlanRepository(session),
        monthly_plan_repository=SqlAlchemyMonthlyPlanRepository(session),
        plan_status_repository=SqlAlchemyPlanStatusRepository(session),
        unit_of_work=SqlAlchemyUnitOfWork(session),
    )


def get_plan_deletion_service(
    session: Annotated[AsyncSession, Depends(get_db)],
    planner_calendar_sync_service: Annotated[PlannerCalendarSyncService, Depends(get_planner_calendar_sync_service)],
    recall_calendar_sync_service: Annotated[RecallCalendarSyncService, Depends(get_recall_calendar_sync_service)],
) -> PlanDeletionService:
    """Composes one plan-deletion request's collaborators: the plan's own
    repositories, every progress/recall repository (deletion is scoped to
    the plan's user, not just this plan - see PlanDeletionService's
    docstring), and the two calendar sync services (reused as-is from
    dependencies/calendar.py, the same cross-dependency-file composition
    orchestrator.py already does), all sharing the request's session."""
    return PlanDeletionService(
        study_plan_repository=SqlAlchemyStudyPlanRepository(session),
        daily_plan_repository=SqlAlchemyDailyPlanRepository(session),
        weekly_plan_repository=SqlAlchemyWeeklyPlanRepository(session),
        monthly_plan_repository=SqlAlchemyMonthlyPlanRepository(session),
        study_progress_repository=SqlAlchemyStudyProgressRepository(session),
        topic_progress_repository=SqlAlchemyTopicProgressRepository(session),
        daily_statistic_repository=SqlAlchemyDailyStatisticRepository(session),
        study_session_repository=SqlAlchemyStudySessionRepository(session),
        recall_schedule_repository=SqlAlchemyRecallScheduleRepository(session),
        revision_history_repository=SqlAlchemyRevisionHistoryRepository(session),
        recall_calendar_event_repository=SqlAlchemyRecallCalendarEventRepository(session),
        planner_calendar_sync_service=planner_calendar_sync_service,
        recall_calendar_sync_service=recall_calendar_sync_service,
        unit_of_work=SqlAlchemyUnitOfWork(session),
    )
