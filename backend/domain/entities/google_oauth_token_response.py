from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class GoogleOAuthTokenResponse:
    """The shape of Google's OAuth2 token endpoint response
    (https://oauth2.googleapis.com/token), for both the authorization-code
    exchange and the refresh-token grant. `refresh_token` is `None` on a
    refresh call - Google only issues a refresh token on the first
    authorization (with access_type=offline&prompt=consent); a refresh
    response reuses the caller's existing one, it never reissues it."""

    access_token: str
    refresh_token: str | None
    expires_in: int
    scope: str
    token_type: str
