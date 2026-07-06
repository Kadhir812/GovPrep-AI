import uuid
from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.exceptions.progress import StudyProgressNotFoundError
from db.models.progress.study_progress import StudyProgressModel
from domain.entities.study_progress_record import StudyProgressRecord
from domain.interfaces.study_progress_repository import IStudyProgressRepository


def _to_entity(model: StudyProgressModel) -> StudyProgressRecord:
    return StudyProgressRecord(
        id=model.id,
        user_id=model.user_id,
        study_hours=model.study_hours,
        completion=model.completion,
        average_score=model.average_score,
        last_studied=model.last_studied,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


class SqlAlchemyStudyProgressRepository(IStudyProgressRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_user(self, user_id: uuid.UUID) -> StudyProgressRecord | None:
        result = await self._session.execute(
            select(StudyProgressModel).where(StudyProgressModel.user_id == user_id)
        )
        model = result.scalar_one_or_none()
        return _to_entity(model) if model is not None else None

    async def create(
        self,
        user_id: uuid.UUID,
        study_hours: float = 0.0,
        completion: float = 0.0,
        average_score: float | None = None,
        last_studied: datetime | None = None,
    ) -> StudyProgressRecord:
        model = StudyProgressModel(
            user_id=user_id,
            study_hours=study_hours,
            completion=completion,
            average_score=average_score,
            last_studied=last_studied,
        )
        self._session.add(model)
        await self._session.flush()
        await self._session.refresh(model)
        return _to_entity(model)

    async def update(self, progress: StudyProgressRecord) -> StudyProgressRecord:
        model = await self._session.get(StudyProgressModel, progress.id)
        if model is None:
            raise StudyProgressNotFoundError(f"Study progress {progress.id} not found")

        model.study_hours = progress.study_hours
        model.completion = progress.completion
        model.average_score = progress.average_score
        model.last_studied = progress.last_studied

        await self._session.flush()
        await self._session.refresh(model)
        return _to_entity(model)

    async def delete_by_user(self, user_id: uuid.UUID) -> None:
        await self._session.execute(delete(StudyProgressModel).where(StudyProgressModel.user_id == user_id))
        await self._session.flush()
