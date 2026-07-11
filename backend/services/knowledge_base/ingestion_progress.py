"""Live stage-level progress for (re-)ingestion runs.

The pipeline publishes what it is doing right now (`parsing`, `extracting
tables`, `embedding 300/621`, ...) into a process-level registry;
`DocumentService.get_progress` reads it back so `GET
/documents/{id}/progress` - already polled by the frontend every 3s while a
document is processing - can show real stages instead of a flat 50%.
Process-local by design, same reasoning as reindex_guard.py: BackgroundTasks
ingestion runs inside the API process, so there is nothing to coordinate
across processes. Every update is also logged, so the server console tells
the same story as the UI.

Percent values are per-stage waypoints (embedding interpolates between its
start and end waypoints by batch) - honest about granularity rather than a
fake smooth counter."""

import logging
import threading
import uuid
from dataclasses import dataclass

_logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class IngestionStageSnapshot:
    stage: str
    detail: str
    percent: int


class IngestionProgressReporter:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._stages: dict[uuid.UUID, IngestionStageSnapshot] = {}

    def report(self, document_id: uuid.UUID, stage: str, detail: str = "", percent: int = 0) -> None:
        snapshot = IngestionStageSnapshot(stage=stage, detail=detail, percent=percent)
        with self._lock:
            self._stages[document_id] = snapshot
        _logger.info("ingestion %s: [%d%%] %s%s", document_id, percent, stage, f" - {detail}" if detail else "")

    def get(self, document_id: uuid.UUID) -> IngestionStageSnapshot | None:
        with self._lock:
            return self._stages.get(document_id)

    def clear(self, document_id: uuid.UUID) -> None:
        with self._lock:
            self._stages.pop(document_id, None)


# Shared default: the pipeline writes here and DocumentService reads here
# unless a test injects its own reporter.
progress_reporter = IngestionProgressReporter()
