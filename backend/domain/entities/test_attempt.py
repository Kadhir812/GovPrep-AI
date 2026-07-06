import uuid
from dataclasses import dataclass
from datetime import datetime

TEST_ATTEMPT_STATUS_IN_PROGRESS = "in_progress"
TEST_ATTEMPT_STATUS_COMPLETED = "completed"


@dataclass(frozen=True, slots=True)
class TestAttempt:
    id: uuid.UUID
    test_id: uuid.UUID
    user_id: uuid.UUID
    status: str
    started_at: datetime
    completed_at: datetime | None
