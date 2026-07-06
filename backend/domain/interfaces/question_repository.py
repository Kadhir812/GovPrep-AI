import uuid
from abc import ABC, abstractmethod

from domain.entities.generated_mcq import GeneratedMcq
from domain.entities.question import Question


class IQuestionRepository(ABC):
    @abstractmethod
    async def create_many(self, test_id: uuid.UUID, questions: list[GeneratedMcq]) -> list[Question]: ...

    @abstractmethod
    async def get_by_test_id(self, test_id: uuid.UUID) -> list[Question]: ...
