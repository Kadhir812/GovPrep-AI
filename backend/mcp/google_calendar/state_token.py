import uuid
from datetime import datetime, timedelta, timezone

import jwt

from core.config.settings import Settings
from core.exceptions.google_calendar import InvalidOAuthStateError

_PURPOSE = "google_calendar_oauth_state"
_STATE_EXPIRE_MINUTES = 10


def create_state_token(user_id: uuid.UUID, settings: Settings) -> str:
    """A short-lived, signed token carrying the requesting user's id through
    Google's redirect. Google's callback is a plain browser GET with no
    Authorization header, so the callback route can't use get_current_user -
    this `state` value is the only thing linking that anonymous request back
    to a specific user, so it must be unforgeable, not just base64. Reuses
    the app's own jwt_secret_key (via raw jwt.encode/decode, not
    core/security/jwt.py's access/refresh helpers, which are specific to
    this app's own login tokens) rather than adding another secret for a
    low-value, 10-minute-lived value."""
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "purpose": _PURPOSE,
        "iat": now,
        "exp": now + timedelta(minutes=_STATE_EXPIRE_MINUTES),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def verify_state_token(token: str, settings: Settings) -> uuid.UUID:
    try:
        payload = jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
    except jwt.InvalidTokenError as exc:
        raise InvalidOAuthStateError("OAuth state is invalid or expired") from exc

    if payload.get("purpose") != _PURPOSE:
        raise InvalidOAuthStateError("Token was not issued for Google Calendar OAuth")

    return uuid.UUID(payload["sub"])
