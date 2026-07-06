import uuid
from abc import ABC, abstractmethod
from datetime import datetime

from domain.entities.google_calendar_token import GoogleCalendarToken


class IGoogleCalendarTokenRepository(ABC):
    @abstractmethod
    async def get_by_user_id(self, user_id: uuid.UUID) -> GoogleCalendarToken | None: ...

    @abstractmethod
    async def create(
        self,
        user_id: uuid.UUID,
        access_token: str,
        refresh_token: str,
        expires_at: datetime,
        scope: str,
    ) -> GoogleCalendarToken: ...

    @abstractmethod
    async def update(self, token: GoogleCalendarToken) -> GoogleCalendarToken:
        """Write the row's mutable state back by id: access_token,
        refresh_token, expires_at, scope. Identity fields and created_at are
        never written; updated_at bumps in the database. Whole-record
        contract, same rationale as IRecallScheduleRepository.update.
        Raises GoogleCalendarTokenNotFoundError for an unknown id."""

    @abstractmethod
    async def delete_by_user_id(self, user_id: uuid.UUID) -> None:
        """Remove this user's stored connection - the Disconnect Calendar
        endpoint's only new capability (see calendar-api.md). A no-op if no
        row exists; the caller checks existence first via get_by_user_id if
        it needs to distinguish "was connected" from "already disconnected"."""
