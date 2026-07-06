import uuid
from abc import ABC, abstractmethod

from domain.entities.role import Role
from domain.entities.user import User


class IUserRepository(ABC):
    @abstractmethod
    async def create(self, email: str, hashed_password: str, role: Role) -> User: ...

    @abstractmethod
    async def get_by_email(self, email: str) -> User | None: ...

    @abstractmethod
    async def get_by_id(self, user_id: uuid.UUID) -> User | None: ...
