import chromadb
import pytest

from domain.entities.metadata_filter import MetadataFilter
from rag.retrieval.vector_index import ChromaVectorIndex, _to_chroma_where

_RECORDS = {
    "ids": ["c1", "c2", "c3", "c4"],
    "embeddings": [[1.0, 0.0], [0.99, 0.01], [0.98, 0.02], [0.97, 0.03]],
    "documents": ["doc1", "doc2", "doc3", "doc4"],
    "metadatas": [
        {"unit": "unit_1", "content_type": "concept"},
        {"unit": "unit_1", "content_type": "exercise"},
        {"unit": "unit_2", "content_type": "concept"},
        {"unit": "unit_2", "content_type": "exercise"},
    ],
}


@pytest.fixture
def vector_index() -> ChromaVectorIndex:
    client = chromadb.EphemeralClient()
    index = ChromaVectorIndex(persist_dir="unused", collection_name="test_collection", client=client)
    client.get_or_create_collection("test_collection").add(**_RECORDS)
    return index


def _ids(results) -> set[str]:
    return {result.chunk_id for result in results}


def test_no_filter_returns_all_stored_vectors(vector_index: ChromaVectorIndex):
    results = vector_index.search([1.0, 0.0], top_k=10)

    assert _ids(results) == {"c1", "c2", "c3", "c4"}


def test_empty_filter_behaves_like_no_filter(vector_index: ChromaVectorIndex):
    with_none = vector_index.search([1.0, 0.0], top_k=10, metadata_filter=None)
    with_empty = vector_index.search([1.0, 0.0], top_k=10, metadata_filter=MetadataFilter())

    assert _ids(with_none) == _ids(with_empty) == {"c1", "c2", "c3", "c4"}


def test_single_field_filter_restricts_results(vector_index: ChromaVectorIndex):
    results = vector_index.search([1.0, 0.0], top_k=10, metadata_filter=MetadataFilter(equals={"unit": "unit_1"}))

    assert _ids(results) == {"c1", "c2"}


def test_multi_field_and_filter_restricts_to_single_match(vector_index: ChromaVectorIndex):
    metadata_filter = MetadataFilter(equals={"unit": "unit_1", "content_type": "exercise"})
    results = vector_index.search([1.0, 0.0], top_k=10, metadata_filter=metadata_filter)

    assert _ids(results) == {"c2"}


def test_backward_compatible_when_metadata_filter_omitted(vector_index: ChromaVectorIndex):
    positional_style = vector_index.search([1.0, 0.0], 10)

    assert _ids(positional_style) == {"c1", "c2", "c3", "c4"}


class TestToChromaWhere:
    """Unit tests for the Chroma-syntax translation helper in isolation -
    this is the only place `$and` (or any other Chroma operator) is allowed
    to appear in the codebase."""

    def test_none_filter_yields_no_where_clause(self):
        assert _to_chroma_where(None) is None

    def test_empty_filter_yields_no_where_clause(self):
        assert _to_chroma_where(MetadataFilter()) is None

    def test_single_field_passes_through_without_and(self):
        where = _to_chroma_where(MetadataFilter(equals={"unit": "unit_1"}))

        assert where == {"unit": "unit_1"}

    def test_multi_field_wraps_in_and(self):
        where = _to_chroma_where(MetadataFilter(equals={"unit": "unit_1", "content_type": "exercise"}))

        assert where == {"$and": [{"unit": "unit_1"}, {"content_type": "exercise"}]}
