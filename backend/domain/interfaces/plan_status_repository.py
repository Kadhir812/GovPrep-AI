import uuid
from abc import ABC, abstractmethod


class IPlanStatusRepository(ABC):
    @abstractmethod
    async def append(self, study_plan_id: uuid.UUID, status: str) -> None: ...
