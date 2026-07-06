import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models.auth.refresh_token import RefreshTokenModel
from domain.entities.refresh_token import RefreshToken
from domain.interfaces.refresh_token_repository import IRefreshTokenRepository


def _to_entity(model: RefreshTokenModel) -> RefreshToken:
    return RefreshToken(
        id=model.id,
        jti=model.jti,
        user_id=model.user_id,
        expires_at=model.expires_at,
        revoked=model.revoked,
    )


class SqlAlchemyRefreshTokenRepository(IRefreshTokenRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(self, jti: str, user_id: uuid.UUID, expires_at: datetime) -> RefreshToken:
        model = RefreshTokenModel(jti=jti, user_id=user_id, expires_at=expires_at)
        self._session.add(model)
        await self._session.flush()
        await self._session.refresh(model)
        return _to_entity(model)

    async def get_by_jti(self, jti: str) -> RefreshToken | None:
        result = await self._session.execute(
            select(RefreshTokenModel).where(RefreshTokenModel.jti == jti)
        )
        model = result.scalar_one_or_none()
        return _to_entity(model) if model else None

    async def revoke(self, jti: str) -> None:
        result = await self._session.execute(
            select(RefreshTokenModel).where(RefreshTokenModel.jti == jti)
        )
        model = result.scalar_one_or_none()
        if model:
            model.revoked = True
            await self._session.flush()

    async def revoke_all_for_user(self, user_id: uuid.UUID) -> None:
        result = await self._session.execute(
            select(RefreshTokenModel).where(
                RefreshTokenModel.user_id == user_id, RefreshTokenModel.revoked.is_(False)
            )
        )
        for model in result.scalars():
            model.revoked = True
        await self._session.flush()
