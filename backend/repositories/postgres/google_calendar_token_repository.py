import uuid
from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.config.settings import Settings
from core.exceptions.google_calendar import GoogleCalendarTokenNotFoundError
from core.security.token_encryption import decrypt_token, encrypt_token
from db.models.google_calendar.google_calendar_token import GoogleCalendarTokenModel
from domain.entities.google_calendar_token import GoogleCalendarToken
from domain.interfaces.google_calendar_token_repository import IGoogleCalendarTokenRepository


class SqlAlchemyGoogleCalendarTokenRepository(IGoogleCalendarTokenRepository):
    """Encrypts access/refresh tokens before they reach a row and decrypts
    them back into the domain entity on read - callers (the OAuth service)
    only ever see plaintext tokens; encryption is entirely a persistence
    concern, the same layering as ORM<->domain mapping itself."""

    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self._session = session
        self._settings = settings

    def _to_entity(self, model: GoogleCalendarTokenModel) -> GoogleCalendarToken:
        return GoogleCalendarToken(
            id=model.id,
            user_id=model.user_id,
            access_token=decrypt_token(model.encrypted_access_token, self._settings),
            refresh_token=decrypt_token(model.encrypted_refresh_token, self._settings),
            expires_at=model.expires_at,
            scope=model.scope,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )

    async def get_by_user_id(self, user_id: uuid.UUID) -> GoogleCalendarToken | None:
        result = await self._session.execute(
            select(GoogleCalendarTokenModel).where(GoogleCalendarTokenModel.user_id == user_id)
        )
        model = result.scalar_one_or_none()
        return self._to_entity(model) if model is not None else None

    async def create(
        self,
        user_id: uuid.UUID,
        access_token: str,
        refresh_token: str,
        expires_at: datetime,
        scope: str,
    ) -> GoogleCalendarToken:
        model = GoogleCalendarTokenModel(
            user_id=user_id,
            encrypted_access_token=encrypt_token(access_token, self._settings),
            encrypted_refresh_token=encrypt_token(refresh_token, self._settings),
            expires_at=expires_at,
            scope=scope,
        )
        self._session.add(model)
        await self._session.flush()
        await self._session.refresh(model)
        return self._to_entity(model)

    async def delete_by_user_id(self, user_id: uuid.UUID) -> None:
        await self._session.execute(
            delete(GoogleCalendarTokenModel).where(GoogleCalendarTokenModel.user_id == user_id)
        )
        await self._session.flush()

    async def update(self, token: GoogleCalendarToken) -> GoogleCalendarToken:
        model = await self._session.get(GoogleCalendarTokenModel, token.id)
        if model is None:
            raise GoogleCalendarTokenNotFoundError(f"Google Calendar token {token.id} not found")

        model.encrypted_access_token = encrypt_token(token.access_token, self._settings)
        model.encrypted_refresh_token = encrypt_token(token.refresh_token, self._settings)
        model.expires_at = token.expires_at
        model.scope = token.scope

        await self._session.flush()
        await self._session.refresh(model)
        return self._to_entity(model)
