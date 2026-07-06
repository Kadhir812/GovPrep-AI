import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models.test_agent.question import QuestionModel
from domain.entities.generated_mcq import GeneratedMcq
from domain.entities.question import QUESTION_TYPE_MCQ, Question
from domain.interfaces.question_repository import IQuestionRepository


def _to_entity(model: QuestionModel) -> Question:
    return Question(
        id=model.id,
        test_id=model.test_id,
        question_text=model.question_text,
        question_type=model.question_type,
        options=tuple(model.options) if model.options else None,
        correct_answer=model.correct_answer,
        order_index=model.order_index,
        topic=model.topic,
        difficulty=model.difficulty,
        created_at=model.created_at,
    )


class SqlAlchemyQuestionRepository(IQuestionRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create_many(self, test_id: uuid.UUID, questions: list[GeneratedMcq]) -> list[Question]:
        if not questions:
            return []

        models = [
            QuestionModel(
                test_id=test_id,
                question_text=mcq.question_text,
                question_type=QUESTION_TYPE_MCQ,
                options=list(mcq.options),
                correct_answer=mcq.correct_answer,
                order_index=index,
                topic=mcq.topic,
                difficulty=mcq.difficulty,
            )
            for index, mcq in enumerate(questions)
        ]
        self._session.add_all(models)
        await self._session.flush()
        for model in models:
            await self._session.refresh(model)
        return [_to_entity(model) for model in models]

    async def get_by_test_id(self, test_id: uuid.UUID) -> list[Question]:
        result = await self._session.execute(
            select(QuestionModel).where(QuestionModel.test_id == test_id).order_by(QuestionModel.order_index)
        )
        return [_to_entity(model) for model in result.scalars().all()]
