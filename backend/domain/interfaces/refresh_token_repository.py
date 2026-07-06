import uuid
from abc import ABC, abstractmethod
from datetime import datetime

from domain.entities.refresh_token import RefreshToken


class IRefreshTokenRepository(ABC):
    @abstractmethod
    async def create(self, jti: str, user_id: uuid.UUID, expires_at: datetime) -> RefreshToken: ...

    @abstractmethod
    async def get_by_jti(self, jti: str) -> RefreshToken | None: ...

    @abstractmethod
    async def revoke(self, jti: str) -> None: ...

    @abstractmethod
    async def revoke_all_for_user(self, user_id: uuid.UUID) -> None: ...
