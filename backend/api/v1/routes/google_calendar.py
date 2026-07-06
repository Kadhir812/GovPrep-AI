from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status

from api.v1.dependencies.auth import get_current_user
from api.v1.dependencies.google_calendar import (
    get_google_calendar_auth_service,
    get_google_calendar_token_repository,
)
from api.v1.schemas.google_calendar import AuthorizationUrlResponse, GoogleCalendarStatusResponse
from core.config.settings import Settings, get_settings
from core.exceptions.google_calendar import GoogleCalendarNotConnectedError, GoogleOAuthError, InvalidOAuthStateError
from domain.entities.user import User
from domain.interfaces.google_calendar_token_repository import IGoogleCalendarTokenRepository
from mcp.google_calendar.google_calendar_auth_service import GoogleCalendarAuthService
from mcp.google_calendar.state_token import verify_state_token

router = APIRouter(prefix="/integrations/google-calendar", tags=["google-calendar"])


@router.get("/authorize", response_model=AuthorizationUrlResponse)
async def authorize(
    auth_service: Annotated[GoogleCalendarAuthService, Depends(get_google_calendar_auth_service)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> AuthorizationUrlResponse:
    """Step 1 of OAuth2: return the URL to send the user's browser to.
    Requires a Bearer token so the resulting `state` can carry this user's
    id through Google's redirect (see google-calendar-auth.md)."""
    return AuthorizationUrlResponse(
        authorization_url=auth_service.get_authorization_url(current_user.id)
    )


@router.get("/callback", response_model=GoogleCalendarStatusResponse)
async def callback(
    code: Annotated[str, Query()],
    state: Annotated[str, Query()],
    auth_service: Annotated[GoogleCalendarAuthService, Depends(get_google_calendar_auth_service)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> GoogleCalendarStatusResponse:
    """Step 2 of OAuth2: Google redirects the browser here with `code` and
    `state` - no Authorization header is possible on this request, so
    identity comes entirely from verifying `state` (see
    mcp/google_calendar/state_token.py), not from get_current_user."""
    try:
        user_id = verify_state_token(state, settings)
    except InvalidOAuthStateError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    try:
        token = await auth_service.complete_authorization(user_id, code)
    except GoogleOAuthError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
    except GoogleCalendarNotConnectedError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return GoogleCalendarStatusResponse(connected=True, scope=token.scope, expires_at=token.expires_at)


@router.get("/status", response_model=GoogleCalendarStatusResponse)
async def status_(
    token_repository: Annotated[IGoogleCalendarTokenRepository, Depends(get_google_calendar_token_repository)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> GoogleCalendarStatusResponse:
    """Whether the caller has linked Google Calendar - repository-direct,
    too simple a lookup to justify a new service (Test Agent result-endpoint
    precedent). Never exposes the raw access token; a future
    calendar-reading stage obtains one in-process via
    GoogleCalendarAuthService.get_valid_access_token()."""
    token = await token_repository.get_by_user_id(current_user.id)
    if token is None:
        return GoogleCalendarStatusResponse(connected=False)
    return GoogleCalendarStatusResponse(connected=True, scope=token.scope, expires_at=token.expires_at)
