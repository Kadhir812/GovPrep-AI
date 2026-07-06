import uuid
from abc import ABC, abstractmethod

from domain.entities.test_attempt import TestAttempt


class ITestAttemptRepository(ABC):
    @abstractmethod
    async def create(self, test_id: uuid.UUID, user_id: uuid.UUID) -> TestAttempt: ...

    @abstractmethod
    async def mark_completed(self, test_attempt_id: uuid.UUID) -> TestAttempt: ...

    @abstractmethod
    async def get_by_id(self, test_attempt_id: uuid.UUID) -> TestAttempt | None: ...
