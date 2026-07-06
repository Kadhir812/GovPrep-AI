from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from core.config.settings import Settings
from core.exceptions.auth import (
    InvalidCredentialsError,
    RefreshTokenInvalidError,
    UserAlreadyExistsError,
)
from core.security.jwt import (
    ExpiredTokenError,
    InvalidTokenError,
    TokenType,
    create_access_token,
    create_refresh_token,
    decode_token,
)
from core.security.password import hash_password, verify_password
from domain.entities.role import Role
from domain.entities.user import User
from domain.interfaces.refresh_token_repository import IRefreshTokenRepository
from domain.interfaces.user_repository import IUserRepository


@dataclass(frozen=True, slots=True)
class TokenPair:
    access_token: str
    refresh_token: str


class AuthService:
    def __init__(
        self,
        user_repository: IUserRepository,
        refresh_token_repository: IRefreshTokenRepository,
        settings: Settings,
    ) -> None:
        self._users = user_repository
        self._refresh_tokens = refresh_token_repository
        self._settings = settings

    async def register(self, email: str, password: str, role: Role) -> User:
        if await self._users.get_by_email(email) is not None:
            raise UserAlreadyExistsError(f"User with email {email} already exists")
        return await self._users.create(
            email=email, hashed_password=hash_password(password), role=role
        )

    async def login(self, email: str, password: str) -> TokenPair:
        user = await self._users.get_by_email(email)
        if user is None or not user.is_active or not verify_password(password, user.hashed_password):
            raise InvalidCredentialsError("Invalid email or password")
        return await self._issue_token_pair(user)

    async def refresh(self, refresh_token: str) -> TokenPair:
        try:
            decoded = decode_token(refresh_token, self._settings)
        except (InvalidTokenError, ExpiredTokenError) as exc:
            raise RefreshTokenInvalidError("Refresh token is invalid or expired") from exc

        if decoded.type is not TokenType.REFRESH or decoded.jti is None:
            raise RefreshTokenInvalidError("Token is not a refresh token")

        stored = await self._refresh_tokens.get_by_jti(decoded.jti)
        if stored is None or stored.revoked:
            raise RefreshTokenInvalidError("Refresh token has been revoked")

        user = await self._users.get_by_id(stored.user_id)
        if user is None or not user.is_active:
            raise RefreshTokenInvalidError("User no longer active")

        await self._refresh_tokens.revoke(decoded.jti)
        return await self._issue_token_pair(user)

    async def logout(self, refresh_token: str) -> None:
        try:
            decoded = decode_token(refresh_token, self._settings)
        except (InvalidTokenError, ExpiredTokenError):
            return
        if decoded.jti is not None:
            await self._refresh_tokens.revoke(decoded.jti)

    async def _issue_token_pair(self, user: User) -> TokenPair:
        access_token = create_access_token(str(user.id), user.role.value, self._settings)
        refresh_token, jti = create_refresh_token(str(user.id), self._settings)
        expires_at = datetime.now(timezone.utc) + timedelta(days=self._settings.refresh_token_expire_days)
        await self._refresh_tokens.create(jti=jti, user_id=user.id, expires_at=expires_at)
        return TokenPair(access_token=access_token, refresh_token=refresh_token)
