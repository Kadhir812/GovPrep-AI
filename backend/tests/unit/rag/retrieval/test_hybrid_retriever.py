from domain.entities.metadata_filter import MetadataFilter
from domain.entities.processed_query import ProcessedQuery
from domain.entities.scored_chunk import ScoredChunk
from domain.interfaces.keyword_index import IKeywordIndex
from domain.interfaces.vector_index import IVectorIndex
from rag.retrieval.hybrid_retriever import HybridRetriever


class _RecordingVectorIndex(IVectorIndex):
    def __init__(self) -> None:
        self.received_filter: MetadataFilter | None = "unset"  # type: ignore[assignment]

    def search(self, query_embedding, top_k, metadata_filter=None):
        self.received_filter = metadata_filter
        return [ScoredChunk(chunk_id="v1", text="vector hit", metadata={}, score=1.0)]

    def get_all(self):
        return []

    def count(self):
        return 0


class _RecordingKeywordIndex(IKeywordIndex):
    def __init__(self) -> None:
        self.received_filter: MetadataFilter | None = "unset"  # type: ignore[assignment]

    def search(self, keywords, top_k, metadata_filter=None):
        self.received_filter = metadata_filter
        return [ScoredChunk(chunk_id="k1", text="keyword hit", metadata={}, score=1.0)]


def _query() -> ProcessedQuery:
    return ProcessedQuery(original_query="q", normalized_query="q", keywords=("q",))


def test_no_filter_forwards_none_to_both_indexes_unchanged():
    vector_index = _RecordingVectorIndex()
    keyword_index = _RecordingKeywordIndex()
    retriever = HybridRetriever(vector_index=vector_index, keyword_index=keyword_index)

    retriever.retrieve(_query(), [1.0, 0.0], top_k=5)

    assert vector_index.received_filter is None
    assert keyword_index.received_filter is None


def test_metadata_filter_forwarded_identically_to_both_indexes():
    vector_index = _RecordingVectorIndex()
    keyword_index = _RecordingKeywordIndex()
    retriever = HybridRetriever(vector_index=vector_index, keyword_index=keyword_index)
    metadata_filter = MetadataFilter(equals={"unit": "unit_1"})

    retriever.retrieve(_query(), [1.0, 0.0], top_k=5, metadata_filter=metadata_filter)

    assert vector_index.received_filter is metadata_filter
    assert keyword_index.received_filter is metadata_filter


def test_backward_compatible_positional_call_without_filter():
    vector_index = _RecordingVectorIndex()
    keyword_index = _RecordingKeywordIndex()
    retriever = HybridRetriever(vector_index=vector_index, keyword_index=keyword_index)

    results = retriever.retrieve(_query(), [1.0, 0.0], 5)

    assert {r.chunk_id for r in results} == {"v1", "k1"}
    assert vector_index.received_filter is None
    assert keyword_index.received_filter is None
