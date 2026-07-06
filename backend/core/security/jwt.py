import uuid
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any

import jwt
from pydantic import BaseModel

from core.config.settings import Settings


class TokenType(str, Enum):
    ACCESS = "access"
    REFRESH = "refresh"


class DecodedToken(BaseModel):
    sub: str
    role: str | None = None
    jti: str | None = None
    type: TokenType


class InvalidTokenError(Exception):
    pass


class ExpiredTokenError(Exception):
    pass


def _encode(payload: dict[str, Any], expires_delta: timedelta, settings: Settings) -> str:
    now = datetime.now(timezone.utc)
    payload = {**payload, "iat": now, "exp": now + expires_delta}
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def create_access_token(user_id: str, role: str, settings: Settings) -> str:
    payload = {"sub": user_id, "role": role, "type": TokenType.ACCESS.value}
    expires_delta = timedelta(minutes=settings.access_token_expire_minutes)
    return _encode(payload, expires_delta, settings)


def create_refresh_token(user_id: str, settings: Settings) -> tuple[str, str]:
    jti = str(uuid.uuid4())
    payload = {"sub": user_id, "jti": jti, "type": TokenType.REFRESH.value}
    expires_delta = timedelta(days=settings.refresh_token_expire_days)
    token = _encode(payload, expires_delta, settings)
    return token, jti


def decode_token(token: str, settings: Settings) -> DecodedToken:
    try:
        payload = jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
    except jwt.ExpiredSignatureError as exc:
        raise ExpiredTokenError from exc
    except jwt.InvalidTokenError as exc:
        raise InvalidTokenError from exc
    return DecodedToken(**payload)
