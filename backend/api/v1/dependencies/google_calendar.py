from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from core.config.settings import Settings, get_settings
from db.session import get_db
from domain.interfaces.google_calendar_token_repository import IGoogleCalendarTokenRepository
from mcp.google_calendar.google_calendar_auth_service import GoogleCalendarAuthService
from mcp.google_calendar.oauth_client import GoogleOAuthClient
from repositories.postgres.google_calendar_token_repository import SqlAlchemyGoogleCalendarTokenRepository


def get_google_calendar_token_repository(
    session: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> IGoogleCalendarTokenRepository:
    return SqlAlchemyGoogleCalendarTokenRepository(session, settings)


def get_google_calendar_auth_service(
    token_repository: Annotated[
        IGoogleCalendarTokenRepository, Depends(get_google_calendar_token_repository)
    ],
    settings: Annotated[Settings, Depends(get_settings)],
) -> GoogleCalendarAuthService:
    """Composes one request's collaborators - the OAuth2 protocol client and
    the encrypting token repository - same one-composition-function pattern
    as get_recall_pipeline."""
    oauth_client = GoogleOAuthClient(
        client_id=settings.google_client_id,
        client_secret=settings.google_client_secret,
        redirect_uri=settings.google_redirect_uri,
        scopes=settings.google_calendar_scopes,
    )
    return GoogleCalendarAuthService(
        oauth_client=oauth_client, token_repository=token_repository, settings=settings
    )
