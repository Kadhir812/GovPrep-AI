import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models.test_agent.answer import AnswerModel
from domain.entities.answer import Answer
from domain.entities.evaluated_answer import EvaluatedAnswer
from domain.interfaces.answer_repository import IAnswerRepository


def _to_entity(model: AnswerModel) -> Answer:
    return Answer(
        id=model.id,
        test_attempt_id=model.test_attempt_id,
        question_id=model.question_id,
        answer_text=model.answer_text,
        is_correct=model.is_correct,
        answered_at=model.answered_at,
    )


class SqlAlchemyAnswerRepository(IAnswerRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create_many(self, test_attempt_id: uuid.UUID, answers: list[EvaluatedAnswer]) -> list[Answer]:
        if not answers:
            return []

        models = [
            AnswerModel(
                test_attempt_id=test_attempt_id,
                question_id=answer.question_id,
                answer_text=answer.answer_text,
                is_correct=answer.is_correct,
            )
            for answer in answers
        ]
        self._session.add_all(models)
        await self._session.flush()
        for model in models:
            await self._session.refresh(model)
        return [_to_entity(model) for model in models]

    async def get_by_test_attempt_id(self, test_attempt_id: uuid.UUID) -> list[Answer]:
        result = await self._session.execute(
            select(AnswerModel).where(AnswerModel.test_attempt_id == test_attempt_id)
        )
        return [_to_entity(model) for model in result.scalars().all()]
