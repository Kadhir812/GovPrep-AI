import uuid
from dataclasses import dataclass
from datetime import datetime

from domain.entities.role import Role


@dataclass(frozen=True, slots=True)
class User:
    id: uuid.UUID
    email: str
    hashed_password: str
    role: Role
    is_active: bool
    created_at: datetime
