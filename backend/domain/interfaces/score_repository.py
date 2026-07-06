import uuid
from abc import ABC, abstractmethod

from domain.entities.score import Score


class IScoreRepository(ABC):
    @abstractmethod
    async def create(
        self, test_attempt_id: uuid.UUID, total_questions: int, correct_answers: int, score_percent: float
    ) -> Score: ...

    @abstractmethod
    async def get_by_test_attempt_id(self, test_attempt_id: uuid.UUID) -> Score | None: ...
