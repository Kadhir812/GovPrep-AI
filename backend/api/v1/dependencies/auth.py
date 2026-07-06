import uuid
from collections.abc import Callable, Coroutine
from typing import Annotated, Any

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from core.config.settings import Settings, get_settings
from core.security.jwt import ExpiredTokenError, InvalidTokenError, TokenType, decode_token
from db.session import get_db
from domain.entities.role import Role
from domain.entities.user import User
from domain.interfaces.refresh_token_repository import IRefreshTokenRepository
from domain.interfaces.user_repository import IUserRepository
from repositories.postgres.refresh_token_repository import SqlAlchemyRefreshTokenRepository
from repositories.postgres.user_repository import SqlAlchemyUserRepository
from services.auth.auth_service import AuthService

_bearer_scheme = HTTPBearer(auto_error=True)


def get_user_repository(session: Annotated[AsyncSession, Depends(get_db)]) -> IUserRepository:
    return SqlAlchemyUserRepository(session)


def get_refresh_token_repository(
    session: Annotated[AsyncSession, Depends(get_db)],
) -> IRefreshTokenRepository:
    return SqlAlchemyRefreshTokenRepository(session)


def get_auth_service(
    user_repository: Annotated[IUserRepository, Depends(get_user_repository)],
    refresh_token_repository: Annotated[IRefreshTokenRepository, Depends(get_refresh_token_repository)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthService:
    return AuthService(user_repository, refresh_token_repository, settings)


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(_bearer_scheme)],
    user_repository: Annotated[IUserRepository, Depends(get_user_repository)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> User:
    try:
        decoded = decode_token(credentials.credentials, settings)
    except (InvalidTokenError, ExpiredTokenError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token"
        ) from exc

    if decoded.type is not TokenType.ACCESS:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not an access token")

    user = await user_repository.get_by_id(uuid.UUID(decoded.sub))
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found or inactive")

    return user


def require_role(*allowed_roles: Role) -> Callable[[User], Coroutine[Any, Any, User]]:
    async def _check(current_user: Annotated[User, Depends(get_current_user)]) -> User:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient role permissions"
            )
        return current_user

    return _check
