import threading
from dataclasses import dataclass

from domain.interfaces.vector_index import IVectorIndex


@dataclass
class _CacheEntry:
    chunk_count: int
    subjects: list[str]


class SubjectCatalog:
    """Process-level catalog of the distinct `subject` values present in a
    Chroma collection's chunk metadata - what the Study page's subject
    selector offers. Same caching posture as Bm25IndexCache (see
    bm25_index_cache.py): deriving the list needs a full metadata scan
    (`IVectorIndex.get_all()`), so the result is cached and only recomputed
    when the collection's chunk count changes (upload, delete,
    re-ingestion). `IVectorIndex.count()` is a metadata-only lookup, so the
    staleness check per request costs nothing close to the scan.

    Subjects are returned sorted and exclude empty values - chunks ingested
    before subject metadata existed (see docs/subject-metadata.md) simply
    don't contribute until re-ingested."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._entries: dict[str, _CacheEntry] = {}

    def get_or_build(self, vector_index: IVectorIndex, cache_key: str) -> list[str]:
        with self._lock:
            current_count = vector_index.count()
            entry = self._entries.get(cache_key)
            if entry is not None and entry.chunk_count == current_count:
                return entry.subjects

            indexed_chunks = vector_index.get_all()
            subjects = sorted(
                {
                    str(chunk.metadata["subject"])
                    for chunk in indexed_chunks
                    if chunk.metadata.get("subject")
                }
            )
            # Key the entry to the data actually scanned, not the separately-
            # queried count (same self-consistency reasoning as Bm25IndexCache).
            self._entries[cache_key] = _CacheEntry(chunk_count=len(indexed_chunks), subjects=subjects)
            return subjects

    def invalidate(self, cache_key: str | None = None) -> None:
        with self._lock:
            if cache_key is None:
                self._entries.clear()
            else:
                self._entries.pop(cache_key, None)


_process_catalog = SubjectCatalog()


def get_cached_subjects(vector_index: IVectorIndex, persist_dir: str, collection_name: str) -> list[str]:
    """Process-level accessor for DI wiring: every caller pointed at the same
    (persist_dir, collection_name) shares one cached subject list for the
    lifetime of the running process, rescanned only when that collection's
    chunk count changes."""
    cache_key = f"{persist_dir}::{collection_name}"
    return _process_catalog.get_or_build(vector_index, cache_key)


def invalidate_cached_subjects(persist_dir: str, collection_name: str) -> None:
    """Force the next request to rescan. Needed after operations that change
    chunk metadata without changing the chunk count (re-indexing, backfills) -
    the automatic count-based check cannot see those."""
    _process_catalog.invalidate(f"{persist_dir}::{collection_name}")
