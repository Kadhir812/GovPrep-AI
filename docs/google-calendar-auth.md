# Google Calendar — Authentication

OAuth2 authorization-code flow for connecting a user's Google account, encrypted-at-rest token
storage, and transparent refresh of expired access tokens. This is **connect-account**
authorization, not app login: it never replaces or touches this app's own email/password + JWT
authentication ([authentication.md](authentication.md)) — a user still logs into this app the
normal way, then separately grants it permission to read their Google Calendar. **No calendar
events** (nothing here calls Calendar's Events API — this stage stops at "have a valid access
token") and **no Planner integration** (`PlannerService`/`ApprovalService` are untouched; nothing
here is called by or calls into the Planner), per scope.

## Why login and calendar authorization stay separate

The same OAuth2 protocol can answer two different questions: "who is this user in our app"
(identity/login) and "what may our app do with a third-party API on their behalf"
(authorization). This codebase already has a working, tested identity system
([authentication.md](authentication.md): email/password, JWT access/refresh, RBAC) that doesn't
assume every user has a Google account. Folding Google Sign-In into login would be a materially
different, larger change to `AuthService`/`UserModel` (nullable password, linking a Google
account id, deciding trust in Google's email-verified claim) — a deliberate decision, not
something to fold in as a side effect of adding Calendar support. The two flows share only the
OAuth2 *protocol* and, narrowly, the `TOKEN_ENCRYPTION_KEY`/repository pattern this stage
introduces — reusable if a Notion integration needs the same shape later, but Notion is its own
OAuth provider with its own client id/secret/token endpoint regardless of how a user logs in
here.

## Workflow

```
GET /authorize   (Bearer token)
  -> build_authorization_url(state)     state = signed JWT carrying user_id
  -> {authorization_url}                caller redirects the user's browser there

  ... user consents on Google's site ...

GET /callback    (no auth - Google's redirect, code + state query params)
  -> verify_state_token(state) -> user_id
  -> exchange_code(code)                 GoogleOAuthClient -> GoogleOAuthTokenResponse
  -> store (create or update)            IGoogleCalendarTokenRepository (encrypts at rest)
  -> {connected: true, scope, expires_at}

(in-process, no route)
get_valid_access_token(user_id)
  -> load stored token
  -> not expiring soon?  -> return access_token as-is
  -> expiring/expired?   -> refresh_access_token(refresh_token) -> persist -> return new access_token
```

## Layers

| Layer | Path | Responsibility |
|---|---|---|
| OAuth2 protocol client | `backend/mcp/google_calendar/oauth_client.py` | `GoogleOAuthClient` — build the consent URL, exchange a code, refresh a token. No DB, no encryption |
| State token | `backend/mcp/google_calendar/state_token.py` | `create_state_token` / `verify_state_token` — short-lived signed JWT carrying `user_id` through Google's redirect |
| Auth service | `backend/mcp/google_calendar/google_calendar_auth_service.py` | `GoogleCalendarAuthService` — the three responsibilities this task asks for |
| Domain entities | `backend/domain/entities/{google_oauth_token_response,google_calendar_token}.py` | `GoogleOAuthTokenResponse` (Google's token endpoint shape), `GoogleCalendarToken` (persisted, plaintext-in-memory) |
| Domain interface | `backend/domain/interfaces/google_calendar_token_repository.py` | `IGoogleCalendarTokenRepository` |
| Model + migration | `backend/db/models/google_calendar/google_calendar_token.py`, `db/migrations/versions/c36793d85a70_*.py` | `GoogleCalendarTokenModel` (`google_calendar_tokens` table) |
| Repository | `backend/repositories/postgres/google_calendar_token_repository.py` | `SqlAlchemyGoogleCalendarTokenRepository` — encrypts on write, decrypts on read |
| Encryption utility | `backend/core/security/token_encryption.py` | `encrypt_token` / `decrypt_token` (Fernet) |
| Exceptions | `backend/core/exceptions/google_calendar.py` | `GoogleOAuthError`, `GoogleCalendarNotConnectedError`, `InvalidOAuthStateError`, `GoogleCalendarTokenNotFoundError` |
| API | `backend/api/v1/{routes,schemas,dependencies}/google_calendar.py` | Three endpoints under `/api/v1/integrations/google-calendar` |

## Storing tokens securely

`GoogleCalendarTokenModel.encrypted_access_token` / `.encrypted_refresh_token` are `Text` columns
holding **ciphertext only** — Fernet (AES-128-CBC + HMAC, authenticated symmetric encryption),
keyed by `TOKEN_ENCRYPTION_KEY` (a generated Fernet key, new required env var). Encryption/
decryption happens entirely inside `SqlAlchemyGoogleCalendarTokenRepository` — every layer above
it (`GoogleCalendarAuthService`, the routes) only ever sees plaintext tokens on the
`GoogleCalendarToken` domain entity, the same way ORM↔domain mapping is already a
repository-only concern. This is deliberately **not** password hashing (`pwdlib`,
[authentication.md](authentication.md)): a password only ever needs to be *verified*, never
recovered, so a one-way hash is correct there; a Google access/refresh token must be recovered in
plaintext to actually call Google's APIs with it later, so it needs reversible, keyed encryption
instead. A wrong or rotated key raises `TokenEncryptionError` on decrypt rather than silently
returning garbage.

One row per user (`UniqueConstraint`/unique index on `user_id`, the same one-per-user shape as
`study_progress`) — re-authorization updates the existing row in place rather than creating a
second one.

## OAuth2 flow details

- **`access_type=offline&prompt=consent`** on the authorization URL is what makes Google include
  a `refresh_token` in the code exchange — without it, a user who has already granted consent
  once gets no `refresh_token` on a later re-consent, which would make "refresh expired tokens"
  impossible to support. If Google still omits one (e.g. a race on prior consent) and there's no
  existing stored `refresh_token` to fall back to, `complete_authorization` raises
  `GoogleCalendarNotConnectedError` rather than silently storing a token pair that can never be
  refreshed.
- **`state` is a signed, 10-minute JWT** (`purpose=google_calendar_oauth_state`, reusing the
  app's own `JWT_SECRET_KEY` rather than adding a second secret for a low-value, short-lived
  value) carrying `user_id`. This exists because Google's callback is a plain, unauthenticated
  browser redirect — there is no `Authorization` header to run `get_current_user` against — so
  `state` is the *only* thing linking that request back to a specific user, and it must be
  unforgeable, not just opaque. A wrong purpose claim or an expired token raises
  `InvalidOAuthStateError` → `400`.
- **Refreshing never resends a `refresh_token`** — Google's refresh-grant response only ever
  returns a new `access_token` (plus `expires_in`/`scope`); `get_valid_access_token` keeps the
  existing stored `refresh_token` when the refresh response's is `None`, so a refresh can never
  accidentally erase the one credential the whole flow depends on.
- **Refresh runs on a 60-second safety buffer**, not exact expiry — a request that started just
  before the real expiry shouldn't fail because the token died mid-flight.

## API

Three endpoints under `/api/v1/integrations/google-calendar`:

| Method | Path | Auth | Backs onto |
|---|---|---|---|
| GET | `/authorize` | Bearer | `GoogleCalendarAuthService.get_authorization_url()` — returns `{authorization_url}` |
| GET | `/callback` | **none** (Google's redirect; `state` carries identity) | `GoogleCalendarAuthService.complete_authorization()` — returns `{connected, scope, expires_at}` |
| GET | `/status` | Bearer | `IGoogleCalendarTokenRepository.get_by_user_id` directly — too simple a lookup for a service (Test Agent result-endpoint precedent) |

No endpoint ever returns a raw access or refresh token — a future calendar-reading stage is
expected to call `GoogleCalendarAuthService.get_valid_access_token(user_id)` in-process, the same
way `RagRetrievalService` is called in-process by the Study/Test Agents rather than through an
endpoint. This keeps "no calendar events" a real boundary: even a client holding a valid Bearer
token cannot use this API to extract a token usable for a direct Google API call from outside.

## Dependencies

Added to `backend/requirements.txt`: `httpx==0.28.1` (pinned explicitly — previously only an
transitive dependency; used directly here for Google's token endpoint, matching the async style
of every other outbound call in this codebase) and `cryptography==49.0.0` (Fernet symmetric
encryption; no existing dependency provided this).

## Configuration

Added to `backend/.env.example`:
```
GOOGLE_CLIENT_ID=replace-me.apps.googleusercontent.com
GOOGLE_CLIENT_SECRET=replace-me
GOOGLE_REDIRECT_URI=http://localhost:8000/api/v1/integrations/google-calendar/callback
GOOGLE_CALENDAR_SCOPES=https://www.googleapis.com/auth/calendar.readonly
TOKEN_ENCRYPTION_KEY=replace-me-with-a-fernet-generate-key
```
`TOKEN_ENCRYPTION_KEY` must be a real Fernet key (`Fernet.generate_key()`), not an arbitrary
string — the local dev `.env` was seeded with a freshly generated one. `GOOGLE_CLIENT_ID`/
`GOOGLE_CLIENT_SECRET` are left as placeholders (no real Google OAuth app is configured in this
environment); everything provable without them (state signing, encryption at rest, storage,
refresh logic, routing, auth enforcement) was verified with `GoogleOAuthClient`'s network calls
mocked, per below. `GOOGLE_CALENDAR_SCOPES` defaults to the read-only Calendar scope — the
minimal privilege this stage's boundary needs, even though nothing reads events yet.

## Verified behavior

**Encryption**: a round-trip through `encrypt_token`/`decrypt_token` reproduces the original
plaintext; decrypting with a different key raises `TokenEncryptionError` rather than returning
corrupted text.

**State tokens**: sign → verify round-trips to the original `user_id`; a token with the wrong
`purpose` claim and an expired token both raise `InvalidOAuthStateError`.

**`GoogleOAuthClient`** against a mocked `httpx` transport (no real Google credentials exist in
this environment, so no live call was made or attempted): the authorization URL carries
`access_type=offline`, `prompt=consent`, and the given `state`; `exchange_code`/
`refresh_access_token` post the correct `grant_type` and body fields and parse a realistic
Google-shaped JSON response; a `400` response from the mocked endpoint raises `GoogleOAuthError`.

**`GoogleCalendarAuthService`** against the **live Postgres container** (real
`SqlAlchemyGoogleCalendarTokenRepository`, a stubbed OAuth client standing in for Google itself):
`get_valid_access_token` on a never-connected user raised `GoogleCalendarNotConnectedError`;
`complete_authorization` stored a token whose raw `encrypted_access_token`/
`encrypted_refresh_token` Postgres columns did **not** contain the plaintext token value (proving
at-rest encryption, not just an interface promise); a fresh token was returned unchanged with
zero refresh calls; an expired token triggered exactly one refresh call, persisted the new access
token, and **kept the original `refresh_token`** (the stub's refresh response returned none, per
Google's real behavior); re-authorizing updated the same row (`id` unchanged, still exactly one
row for that user) rather than creating a duplicate. Cleanup cascade-deleted everything.

**API**, driven end-to-end through the real app (`httpx.AsyncClient` on ASGI transport, real JWT
register/login) against the **live Postgres container**, with only the OAuth client dependency
overridden by the same stub (state signing, encryption, repository, and routing are all real):
`/authorize` and `/status` returned `403` without a token; `/status` before linking returned
`{connected: false}`; `/authorize` returned a genuine Google consent URL carrying a verifiable
`state`; `/callback` — called with **no Authorization header at all**, exactly as Google's
redirect would arrive — completed the exchange and returned `{connected: true, ...}`; a forged
`state` returned `400`; `/status` after linking reported `connected: true` with scope/expiry; no
response body at any point contained a raw Google token string; Postgres held exactly one row
with an encrypted `encrypted_access_token` column.

**Migration** `c36793d85a70`: `alembic revision --autogenerate` against the live Postgres
container (model registered in `env.py` first); `upgrade` applied cleanly; the table, its unique
index on `user_id`, and the CASCADE foreign key were confirmed via `information_schema`;
`downgrade`/re-`upgrade` cycled cleanly; a final autogenerate drift check produced no new
operations.

## Known gaps / next steps

- Reading/writing events now has its own stage — `GoogleCalendarService` (see
  [google-calendar-events.md](google-calendar-events.md)), which calls
  `get_valid_access_token` exactly as intended here and adds no Calendar API
  awareness to this file.
- No Planner integration — nothing here is called by `PlannerService`/`ApprovalService`, and
  nothing here calls them, per scope.
- No disconnect/revoke endpoint — a user can re-authorize (overwriting the stored tokens) but
  there's no route to delete the row or call Google's revoke endpoint.
- Real Google OAuth credentials (`GOOGLE_CLIENT_ID`/`GOOGLE_CLIENT_SECRET`) aren't configured in
  this environment, so the actual live exchange with Google's servers is unverified here —
  everything provable without them (protocol shape, storage, encryption, refresh logic, routing)
  was verified against a stub standing in for Google's token endpoint.
- No Notion OAuth — a separate integration with its own provider-specific client/token endpoint;
  this stage's encryption/repository shape is reusable for it, but nothing has been built.
- Google Sign-In as an app login method was explicitly considered and declined for this task —
  see "Why login and calendar authorization stay separate" above; `AuthService`
  ([authentication.md](authentication.md)) is unchanged.
