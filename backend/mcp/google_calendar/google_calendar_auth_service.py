import dataclasses
import uuid
from datetime import datetime, timedelta, timezone

from core.config.settings import Settings
from core.exceptions.google_calendar import GoogleCalendarNotConnectedError
from domain.entities.google_calendar_token import GoogleCalendarToken
from domain.interfaces.google_calendar_token_repository import IGoogleCalendarTokenRepository
from mcp.google_calendar.oauth_client import GoogleOAuthClient
from mcp.google_calendar.state_token import create_state_token

# How much earlier than the real expiry a token is treated as due for
# refresh - a request that started just before expiry shouldn't fail
# because the token died mid-flight.
_EXPIRY_SAFETY_BUFFER_SECONDS = 60


class GoogleCalendarAuthService:
    """Owns the three responsibilities this task asks for - OAuth2 (start
    the flow, complete it), secure storage (delegated entirely to
    IGoogleCalendarTokenRepository, which encrypts at rest - this service
    never sees ciphertext or a raw DB row), and refreshing expired tokens.
    Deliberately stops there: no calendar-event reads/writes, and nothing
    here is called by the Planner (see google-calendar-auth.md's explicit
    scope boundary).

    No IUnitOfWork: like AuthService, every method here runs inside one
    request and relies on the request-scoped session's commit-on-success
    (db/session/get_db) rather than owning its own transaction boundary -
    there's no background-task context to justify one."""

    def __init__(
        self,
        oauth_client: GoogleOAuthClient,
        token_repository: IGoogleCalendarTokenRepository,
        settings: Settings,
    ) -> None:
        self._oauth_client = oauth_client
        self._token_repository = token_repository
        self._settings = settings

    def get_authorization_url(self, user_id: uuid.UUID) -> str:
        """Step 1 of OAuth2: build the consent-screen URL, with `state`
        carrying this user's id so the later callback can attribute the
        code it receives back to them without any Authorization header."""
        state = create_state_token(user_id, self._settings)
        return self._oauth_client.build_authorization_url(state)

    async def complete_authorization(self, user_id: uuid.UUID, code: str) -> GoogleCalendarToken:
        """Step 2 of OAuth2: exchange the authorization code for tokens and
        store them - creating the user's row on first connection, replacing
        it on a re-authorization (one row per user, the recall_schedule
        upsert shape). Google may omit refresh_token on a re-consent
        exchange where one was already granted; the existing stored
        refresh_token is kept in that case rather than the row losing it."""
        token_response = await self._oauth_client.exchange_code(code)
        expires_at = datetime.now(timezone.utc) + timedelta(seconds=token_response.expires_in)

        existing = await self._token_repository.get_by_user_id(user_id)
        refresh_token = token_response.refresh_token or (existing.refresh_token if existing else None)
        if refresh_token is None:
            # Google didn't send one and there's no prior row to fall back
            # to - this exchange can't support the refresh requirement.
            raise GoogleCalendarNotConnectedError(
                "Google did not return a refresh token; retry with a fresh consent grant"
            )

        if existing is None:
            return await self._token_repository.create(
                user_id=user_id,
                access_token=token_response.access_token,
                refresh_token=refresh_token,
                expires_at=expires_at,
                scope=token_response.scope,
            )
        return await self._token_repository.update(
            dataclasses.replace(
                existing,
                access_token=token_response.access_token,
                refresh_token=refresh_token,
                expires_at=expires_at,
                scope=token_response.scope,
            )
        )

    async def get_valid_access_token(self, user_id: uuid.UUID) -> str:
        """Returns an access token guaranteed not to be (near-)expired,
        transparently refreshing and persisting a new one first if needed.
        This is the "refresh expired tokens" requirement's one entry point -
        a future calendar-reading stage calls this instead of ever reading
        the stored access_token directly, so it can never accidentally use
        a stale one."""
        token = await self._token_repository.get_by_user_id(user_id)
        if token is None:
            raise GoogleCalendarNotConnectedError(f"User {user_id} has not connected Google Calendar")

        if not self._is_expiring_soon(token.expires_at):
            return token.access_token

        token_response = await self._oauth_client.refresh_access_token(token.refresh_token)
        expires_at = datetime.now(timezone.utc) + timedelta(seconds=token_response.expires_in)
        updated = await self._token_repository.update(
            dataclasses.replace(
                token,
                access_token=token_response.access_token,
                # Google's refresh response never resends refresh_token -
                # keep the one already on file.
                refresh_token=token_response.refresh_token or token.refresh_token,
                expires_at=expires_at,
                scope=token_response.scope or token.scope,
            )
        )
        return updated.access_token

    @staticmethod
    def _is_expiring_soon(expires_at: datetime) -> bool:
        buffer = timedelta(seconds=_EXPIRY_SAFETY_BUFFER_SECONDS)
        return datetime.now(timezone.utc) + buffer >= expires_at
