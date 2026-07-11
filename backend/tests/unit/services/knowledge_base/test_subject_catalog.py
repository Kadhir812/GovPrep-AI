from domain.entities.indexed_chunk import IndexedChunk
from domain.entities.metadata_filter import MetadataFilter
from domain.entities.scored_chunk import ScoredChunk
from domain.interfaces.vector_index import IVectorIndex
from services.knowledge_base.subject_catalog import SubjectCatalog


class _FakeVectorIndex(IVectorIndex):
    def __init__(self, subjects_per_chunk: list[str | None]) -> None:
        self._subjects = subjects_per_chunk
        self.get_all_calls = 0

    def search(
        self, query_embedding: list[float], top_k: int, metadata_filter: MetadataFilter | None = None
    ) -> list[ScoredChunk]:
        raise NotImplementedError

    def get_all(self) -> list[IndexedChunk]:
        self.get_all_calls += 1
        return [
            IndexedChunk(
                id=f"c{index}",
                text="text",
                metadata={"subject": subject} if subject is not None else {},
            )
            for index, subject in enumerate(self._subjects)
        ]

    def count(self) -> int:
        return len(self._subjects)


def test_returns_distinct_subjects_sorted():
    index = _FakeVectorIndex(["history", "civics", "history", "economics", "civics"])

    subjects = SubjectCatalog().get_or_build(index, "key")

    assert subjects == ["civics", "economics", "history"]


def test_empty_and_missing_subjects_are_excluded():
    """Chunks ingested before subject metadata existed have no (or an empty)
    subject field - they must not surface as a selectable '' option."""
    index = _FakeVectorIndex(["history", "", None])

    subjects = SubjectCatalog().get_or_build(index, "key")

    assert subjects == ["history"]


def test_scan_is_cached_while_chunk_count_is_unchanged():
    index = _FakeVectorIndex(["history", "geography"])
    catalog = SubjectCatalog()

    first = catalog.get_or_build(index, "key")
    second = catalog.get_or_build(index, "key")

    assert first == second == ["geography", "history"]
    assert index.get_all_calls == 1  # second call served from cache


def test_changed_chunk_count_triggers_a_rescan():
    index = _FakeVectorIndex(["history"])
    catalog = SubjectCatalog()
    assert catalog.get_or_build(index, "key") == ["history"]

    index._subjects = ["history", "geography"]  # simulates a new ingestion

    assert catalog.get_or_build(index, "key") == ["geography", "history"]
    assert index.get_all_calls == 2


def test_distinct_cache_keys_are_independent():
    catalog = SubjectCatalog()
    index_a = _FakeVectorIndex(["history"])
    index_b = _FakeVectorIndex(["economics"])

    assert catalog.get_or_build(index_a, "a") == ["history"]
    assert catalog.get_or_build(index_b, "b") == ["economics"]
    assert index_a.get_all_calls == 1
    assert index_b.get_all_calls == 1
