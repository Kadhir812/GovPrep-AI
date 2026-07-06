from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from api.v1.dependencies.auth import get_auth_service, get_current_user
from api.v1.schemas.auth import (
    LoginRequest,
    LogoutRequest,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
    UserResponse,
)
from core.exceptions.auth import (
    InvalidCredentialsError,
    RefreshTokenInvalidError,
    UserAlreadyExistsError,
)
from domain.entities.user import User
from services.auth.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register(
    request: RegisterRequest, auth_service: Annotated[AuthService, Depends(get_auth_service)]
) -> User:
    try:
        return await auth_service.register(request.email, request.password, request.role)
    except UserAlreadyExistsError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.post("/login", response_model=TokenResponse)
async def login(
    request: LoginRequest, auth_service: Annotated[AuthService, Depends(get_auth_service)]
) -> TokenResponse:
    try:
        tokens = await auth_service.login(request.email, request.password)
    except InvalidCredentialsError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc
    return TokenResponse(access_token=tokens.access_token, refresh_token=tokens.refresh_token)


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    request: RefreshRequest, auth_service: Annotated[AuthService, Depends(get_auth_service)]
) -> TokenResponse:
    try:
        tokens = await auth_service.refresh(request.refresh_token)
    except RefreshTokenInvalidError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc
    return TokenResponse(access_token=tokens.access_token, refresh_token=tokens.refresh_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    request: LogoutRequest, auth_service: Annotated[AuthService, Depends(get_auth_service)]
) -> None:
    await auth_service.logout(request.refresh_token)


@router.get("/me", response_model=UserResponse)
async def me(current_user: Annotated[User, Depends(get_current_user)]) -> User:
    return current_user
