import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models.test_agent.score import ScoreModel
from domain.entities.score import Score
from domain.interfaces.score_repository import IScoreRepository


def _to_entity(model: ScoreModel) -> Score:
    return Score(
        id=model.id,
        test_attempt_id=model.test_attempt_id,
        total_questions=model.total_questions,
        correct_answers=model.correct_answers,
        score_percent=model.score_percent,
        graded_at=model.graded_at,
    )


class SqlAlchemyScoreRepository(IScoreRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(
        self, test_attempt_id: uuid.UUID, total_questions: int, correct_answers: int, score_percent: float
    ) -> Score:
        model = ScoreModel(
            test_attempt_id=test_attempt_id,
            total_questions=total_questions,
            correct_answers=correct_answers,
            score_percent=score_percent,
        )
        self._session.add(model)
        await self._session.flush()
        await self._session.refresh(model)
        return _to_entity(model)

    async def get_by_test_attempt_id(self, test_attempt_id: uuid.UUID) -> Score | None:
        result = await self._session.execute(
            select(ScoreModel).where(ScoreModel.test_attempt_id == test_attempt_id)
        )
        model = result.scalar_one_or_none()
        return _to_entity(model) if model is not None else None
