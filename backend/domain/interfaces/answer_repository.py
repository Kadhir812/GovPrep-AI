import uuid
from abc import ABC, abstractmethod

from domain.entities.answer import Answer
from domain.entities.evaluated_answer import EvaluatedAnswer


class IAnswerRepository(ABC):
    @abstractmethod
    async def create_many(self, test_attempt_id: uuid.UUID, answers: list[EvaluatedAnswer]) -> list[Answer]: ...

    @abstractmethod
    async def get_by_test_attempt_id(self, test_attempt_id: uuid.UUID) -> list[Answer]: ...
