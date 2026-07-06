import uuid
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class RefreshToken:
    id: uuid.UUID
    jti: str
    user_id: uuid.UUID
    expires_at: datetime
    revoked: bool
