from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from agents.recall.recall_pipeline import RecallPipeline
from agents.recall.recall_service import RecallService
from agents.recall.scheduling.recall_interval_calculator import RecallIntervalCalculator
from agents.recall.trend.forgetting_trend_service import ForgettingTrendService
from db.session import get_db
from domain.interfaces.recall_schedule_repository import IRecallScheduleRepository
from domain.interfaces.revision_history_repository import IRevisionHistoryRepository
from repositories.postgres.recall_schedule_repository import SqlAlchemyRecallScheduleRepository
from repositories.postgres.revision_history_repository import SqlAlchemyRevisionHistoryRepository
from repositories.postgres.study_session_repository import SqlAlchemyStudySessionRepository
from repositories.postgres.unit_of_work import SqlAlchemyUnitOfWork


def get_recall_schedule_repository(
    session: Annotated[AsyncSession, Depends(get_db)],
) -> IRecallScheduleRepository:
    return SqlAlchemyRecallScheduleRepository(session)


def get_revision_history_repository(
    session: Annotated[AsyncSession, Depends(get_db)],
) -> IRevisionHistoryRepository:
    return SqlAlchemyRevisionHistoryRepository(session)


def get_recall_pipeline(session: Annotated[AsyncSession, Depends(get_db)]) -> RecallPipeline:
    """Composes one recall request's collaborators - the three recall
    repositories, the two deterministic algorithms, RecallService, and the
    unit of work - all sharing the request's session, same one-composition-
    function pattern as get_planner_pipeline."""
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
    return RecallPipeline(
        recall_service=recall_service,
        study_session_repository=study_session_repository,
        revision_history_repository=revision_history_repository,
        recall_schedule_repository=recall_schedule_repository,
        unit_of_work=SqlAlchemyUnitOfWork(session),
    )
