"""In-process concurrency guard for re-indexing.

One document may have at most one re-index in flight: the route reserves the
document id *before* scheduling the background task and the task releases it
when done, closing the window where two quick requests could both observe
status=completed and both start. Process-local by design - the embedded
Chroma store means a deployment runs one API process, so a distributed lock
would be dead weight; if that ever changes, this is the seam to swap."""

import threading
import uuid

_lock = threading.Lock()
_inflight: set[uuid.UUID] = set()


def try_acquire(document_id: uuid.UUID) -> bool:
    """Reserve the document for re-indexing; False if one is already running."""
    with _lock:
        if document_id in _inflight:
            return False
        _inflight.add(document_id)
        return True


def release(document_id: uuid.UUID) -> None:
    with _lock:
        _inflight.discard(document_id)


def is_inflight(document_id: uuid.UUID) -> bool:
    with _lock:
        return document_id in _inflight
