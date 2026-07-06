from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from db.session import get_db
from domain.interfaces.study_progress_repository import IStudyProgressRepository
from domain.interfaces.topic_progress_repository import ITopicProgressRepository
from repositories.postgres.study_progress_repository import SqlAlchemyStudyProgressRepository
from repositories.postgres.study_session_repository import SqlAlchemyStudySessionRepository
from repositories.postgres.topic_progress_repository import SqlAlchemyTopicProgressRepository
from repositories.postgres.unit_of_work import SqlAlchemyUnitOfWork
from services.progress.progress_analytics_service import ProgressAnalyticsService
from services.progress.progress_pipeline import ProgressPipeline
from services.progress.study_tracking_service import StudyTrackingService


def get_study_progress_repository(
    session: Annotated[AsyncSession, Depends(get_db)],
) -> IStudyProgressRepository:
    return SqlAlchemyStudyProgressRepository(session)


def get_topic_progress_repository(
    session: Annotated[AsyncSession, Depends(get_db)],
) -> ITopicProgressRepository:
    return SqlAlchemyTopicProgressRepository(session)


def get_progress_analytics_service(
    session: Annotated[AsyncSession, Depends(get_db)],
) -> ProgressAnalyticsService:
    return ProgressAnalyticsService(
        study_progress_repository=SqlAlchemyStudyProgressRepository(session),
        topic_progress_repository=SqlAlchemyTopicProgressRepository(session),
    )


def get_progress_pipeline(session: Annotated[AsyncSession, Depends(get_db)]) -> ProgressPipeline:
    """Composes one progress request's collaborators - the two Progress
    services over the three progress repositories and the unit of work, all
    sharing the request's session - same one-composition-function pattern
    as get_recall_pipeline."""
    topic_progress_repository = SqlAlchemyTopicProgressRepository(session)
    study_progress_repository = SqlAlchemyStudyProgressRepository(session)

    return ProgressPipeline(
        study_tracking_service=StudyTrackingService(
            study_session_repository=SqlAlchemyStudySessionRepository(session),
            topic_progress_repository=topic_progress_repository,
            study_progress_repository=study_progress_repository,
            unit_of_work=SqlAlchemyUnitOfWork(session),
        ),
        progress_analytics_service=ProgressAnalyticsService(
            study_progress_repository=study_progress_repository,
            topic_progress_repository=topic_progress_repository,
        ),
    )
