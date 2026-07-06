from urllib.parse import urlencode

import httpx

from core.config.settings import Settings
from core.exceptions.google_calendar import GoogleOAuthError
from domain.entities.google_oauth_token_response import GoogleOAuthTokenResponse

_AUTHORIZATION_ENDPOINT = "https://accounts.google.com/o/oauth2/v2/auth"
_TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"


class GoogleOAuthClient:
    """The OAuth2 protocol only - building the consent-screen URL and
    talking to Google's token endpoint. No database access, no encryption,
    no calendar API calls (see google-calendar-auth.md's scope boundary):
    this class doesn't know a user or a stored token exists, the same
    dependency-free posture as rag/'s modules relative to persistence.

    An httpx.AsyncClient instance can be injected via the `client=`
    constructor parameter, bypassing real network access entirely - the
    same testing seam OpenAIEmbeddingService offers via its own `client=`
    parameter (see embedding-service.md)."""

    def __init__(
        self,
        client_id: str,
        client_secret: str,
        redirect_uri: str,
        scopes: str,
        client: httpx.AsyncClient | None = None,
        timeout: float = 30.0,
    ) -> None:
        self._client_id = client_id
        self._client_secret = client_secret
        self._redirect_uri = redirect_uri
        self._scopes = scopes
        self._client = client or httpx.AsyncClient(timeout=timeout)

    def build_authorization_url(self, state: str) -> str:
        """access_type=offline + prompt=consent are what make Google
        include a refresh_token in the very first code exchange - without
        them a returning user who already granted consent gets no
        refresh_token at all, which would make "refresh expired tokens"
        impossible to support later."""
        params = {
            "client_id": self._client_id,
            "redirect_uri": self._redirect_uri,
            "response_type": "code",
            "scope": self._scopes,
            "access_type": "offline",
            "prompt": "consent",
            "state": state,
        }
        return f"{_AUTHORIZATION_ENDPOINT}?{urlencode(params)}"

    async def exchange_code(self, code: str) -> GoogleOAuthTokenResponse:
        return await self._post_token_request(
            {
                "client_id": self._client_id,
                "client_secret": self._client_secret,
                "redirect_uri": self._redirect_uri,
                "grant_type": "authorization_code",
                "code": code,
            }
        )

    async def refresh_access_token(self, refresh_token: str) -> GoogleOAuthTokenResponse:
        return await self._post_token_request(
            {
                "client_id": self._client_id,
                "client_secret": self._client_secret,
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
            }
        )

    async def _post_token_request(self, data: dict[str, str]) -> GoogleOAuthTokenResponse:
        try:
            response = await self._client.post(_TOKEN_ENDPOINT, data=data)
        except httpx.HTTPError as exc:
            raise GoogleOAuthError(f"Request to Google's token endpoint failed: {exc}") from exc

        if response.status_code >= 400:
            raise GoogleOAuthError(
                f"Google's token endpoint returned {response.status_code}: {response.text}"
            )

        body = response.json()
        return GoogleOAuthTokenResponse(
            access_token=body["access_token"],
            refresh_token=body.get("refresh_token"),
            expires_in=body["expires_in"],
            scope=body.get("scope", ""),
            token_type=body.get("token_type", "Bearer"),
        )
