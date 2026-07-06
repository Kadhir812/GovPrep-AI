from abc import ABC, abstractmethod

from domain.entities.test import Test


class ITestRepository(ABC):
    @abstractmethod
    async def create(self, title: str, topic: str | None, total_questions: int) -> Test: ...
