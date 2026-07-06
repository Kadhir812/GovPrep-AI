# Authentication

JWT-based authentication with access/refresh tokens and role-based access control (`student`, `admin`), built with FastAPI + PostgreSQL following clean architecture.

## Layers

| Layer | Path | Responsibility |
|---|---|---|
| Models | `backend/db/models/` | SQLAlchemy ORM tables: `UserModel` (`users`), `RefreshTokenModel` (`refresh_tokens`) |
| Domain | `backend/domain/entities/` | Persistence-agnostic dataclasses: `User`, `RefreshToken`, `Role` enum |
| Domain interfaces | `backend/domain/interfaces/` | `IUserRepository`, `IRefreshTokenRepository` — abstractions the service depends on (DIP) |
| Repository | `backend/repositories/postgres/` | `SqlAlchemyUserRepository`, `SqlAlchemyRefreshTokenRepository` — implement the interfaces, map ORM ↔ domain entity |
| Service | `backend/services/auth/auth_service.py` | `AuthService` — register, login, refresh, logout business logic |
| Schemas | `backend/api/v1/schemas/auth.py` | Pydantic request/response DTOs |
| Dependencies | `backend/api/v1/dependencies/auth.py` | DI wiring (`get_auth_service`), `get_current_user`, `require_role(*roles)` |
| Routes | `backend/api/v1/routes/auth.py` | FastAPI endpoints |
| Security | `backend/core/security/` | `password.py` (pwdlib hashing), `jwt.py` (PyJWT encode/decode) |
| Config | `backend/core/config/settings.py` | Env-var-backed `Settings` (Pydantic Settings) |

Dependency direction: `routes → service → domain interfaces ← repositories → models`. The service never imports SQLAlchemy or FastAPI directly, so it can be unit-tested with fake repositories.

## Endpoints

All under `/api/v1/auth`:

| Method | Path | Auth | Description |
|---|---|---|---|
| POST | `/register` | none | Create a user with `email`, `password`, `role` (defaults to `student`) |
| POST | `/login` | none | Verify credentials, return access + refresh token pair |
| POST | `/refresh` | none (refresh token in body) | Rotate refresh token, issue new access + refresh pair |
| POST | `/logout` | none (refresh token in body) | Revoke the given refresh token |
| GET | `/me` | Bearer access token | Return the current authenticated user's profile |

## Token design

- **Access token**: short-lived (default 15 min), payload `{sub: user_id, role, type: "access", iat, exp}`. Stateless — verified purely by signature + expiry on every request via `get_current_user`.
- **Refresh token**: longer-lived (default 7 days), payload `{sub: user_id, jti: uuid, type: "refresh", iat, exp}`. The `jti` is also persisted in the `refresh_tokens` table.
- **Rotation + revocation**: `/refresh` looks up the token's `jti` in the DB; if missing or `revoked`, the request is rejected even if the JWT signature is still valid. On success the old row is marked revoked and a new pair is issued. `/logout` revokes a token's row directly. This lets refresh tokens be invalidated before their natural expiry — something a purely stateless JWT can't do.

## Role-based access control

`Role` is a two-value enum: `STUDENT`, `ADMIN`. `require_role(*roles)` in `api/v1/dependencies/auth.py` is a dependency factory other route modules can reuse, e.g. `Depends(require_role(Role.ADMIN))`, to gate endpoints by role without duplicating auth logic.

## Configuration

Environment variables (see `backend/.env.example`):

```
DATABASE_URL=postgresql+asyncpg://user:pass@host:5432/db
JWT_SECRET_KEY=...
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=15
REFRESH_TOKEN_EXPIRE_DAYS=7
```

## Dependencies

`fastapi`, `sqlalchemy[asyncio]` + `asyncpg` (async ORM), `pyjwt` (tokens), `pwdlib[argon2]` (password hashing), `pydantic`/`pydantic-settings` (validation/config). Pinned in `backend/requirements.txt`.

## Known gaps

- No Alembic migrations yet — tables are created via `Base.metadata.create_all` on app startup (`backend/main.py`), which is fine for development but should be replaced with versioned migrations before production use.
- No integration tests against a real PostgreSQL instance yet (unit-level logic was verified against a throwaway venv; DB round-trip is untested).
