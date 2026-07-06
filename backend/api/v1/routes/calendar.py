import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from agents.orchestrator.planner_calendar_sync_service import PlannerCalendarSyncService
from agents.orchestrator.recall_calendar_sync_service import RecallCalendarSyncService
from api.v1.dependencies.auth import get_current_user
from api.v1.dependencies.calendar import get_planner_calendar_sync_service, get_recall_calendar_sync_service
from api.v1.dependencies.google_calendar import (
    get_google_calendar_auth_service,
    get_google_calendar_token_repository,
)
from api.v1.schemas.calendar import SyncPlanResponse
from api.v1.schemas.calendar_events import CalendarEvent, RevisionEvent
from api.v1.schemas.google_calendar import AuthorizationUrlResponse
from api.v1.schemas.recall import GenerateRecallRequest
from core.exceptions.google_calendar import GoogleCalendarNotConnectedError
from core.exceptions.planner import InvalidPlanTransitionError, PlanNotFoundError
from core.exceptions.recall import InsufficientRecallHistoryError
from domain.entities.user import User
from domain.interfaces.google_calendar_token_repository import IGoogleCalendarTokenRepository
from mcp.google_calendar.google_calendar_auth_service import GoogleCalendarAuthService

router = APIRouter(prefix="/calendar", tags=["calendar"])


@router.post("/connect", response_model=AuthorizationUrlResponse)
async def connect_calendar(
    auth_service: Annotated[GoogleCalendarAuthService, Depends(get_google_calendar_auth_service)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> AuthorizationUrlResponse:
    """Start OAuth2 (see google-calendar-auth.md) - reuses
    GoogleCalendarAuthService.get_authorization_url() exactly as
    GET /integrations/google-calendar/authorize already does. Google still
    redirects back to that route's /callback (the app's one configured
    GOOGLE_REDIRECT_URI) to complete the flow; this endpoint just gives
    this API's own callers a /calendar-namespaced way to start it."""
    return AuthorizationUrlResponse(authorization_url=auth_service.get_authorization_url(current_user.id))


@router.delete("/disconnect", status_code=status.HTTP_204_NO_CONTENT)
async def disconnect_calendar(
    token_repository: Annotated[IGoogleCalendarTokenRepository, Depends(get_google_calendar_token_repository)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> None:
    """Remove the caller's stored Google Calendar connection.
    Repository-direct - too simple a lookup+delete to justify a new service
    (Test Agent result-endpoint precedent). 404 if nothing is connected,
    matching DELETE /documents/{id}'s idempotent-404 convention rather than
    a silent no-op 204."""
    existing = await token_repository.get_by_user_id(current_user.id)
    if existing is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Google Calendar is not connected")
    await token_repository.delete_by_user_id(current_user.id)


@router.post("/sync/plan/{plan_id}", response_model=SyncPlanResponse)
async def sync_plan(
    plan_id: uuid.UUID,
    sync_service: Annotated[PlannerCalendarSyncService, Depends(get_planner_calendar_sync_service)],
    _current_user: Annotated[User, Depends(get_current_user)],
) -> SyncPlanResponse:
    """Approve the plan and create one calendar event per study task (see
    planner-calendar-integration.md) - reuses
    PlannerCalendarSyncService.approve_and_sync() exactly; this route adds
    no logic beyond exception-to-status-code mapping."""
    try:
        result = await sync_service.approve_and_sync(plan_id)
    except PlanNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except InvalidPlanTransitionError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except GoogleCalendarNotConnectedError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return SyncPlanResponse.model_validate(result)


@router.post("/sync/recall", response_model=RevisionEvent)
async def sync_recall(
    request: GenerateRecallRequest,
    sync_service: Annotated[RecallCalendarSyncService, Depends(get_recall_calendar_sync_service)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> RevisionEvent:
    """Generate (or regenerate) the recall schedule and create/update its
    revision calendar event (see recall-calendar-integration.md) - reuses
    RecallCalendarSyncService.generate_and_sync() exactly. `topic_id` comes
    from the request body (reusing GenerateRecallRequest as-is - the same
    schema POST /recall/generate takes); `user_id` from the authenticated
    user, never the request, matching every recall/progress route."""
    try:
        result = await sync_service.generate_and_sync(current_user.id, request.topic_id)
    except InsufficientRecallHistoryError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except GoogleCalendarNotConnectedError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return RevisionEvent(
        topic_id=result.recall_result.schedule.topic_id,
        next_revision=result.recall_result.schedule.next_revision,
        event=CalendarEvent.model_validate(result.calendar_event),
    )
