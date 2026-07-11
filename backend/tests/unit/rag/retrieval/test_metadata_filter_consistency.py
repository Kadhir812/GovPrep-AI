"""Cross-engine consistency: vector search (native Chroma `where`) and BM25
search (Python-side `MetadataFilter.matches()`) must agree on which chunk ids
survive the same MetadataFilter, even though they implement filtering through
two completely different mechanisms."""

import chromadb

from domain.entities.indexed_chunk import IndexedChunk
from domain.entities.metadata_filter import MetadataFilter
from rag.retrieval.bm25_index import BM25Index
from rag.retrieval.vector_index import ChromaVectorIndex

_CHUNKS = [
    {
        "id": "c1",
        "text": "Fundamental rights are protected under the constitution.",
        "embedding": [1.0, 0.0],
        "metadata": {"unit": "unit_1", "content_type": "concept"},
    },
    {
        "id": "c2",
        "text": "Fundamental rights exercise example one for citizens.",
        "embedding": [0.99, 0.01],
        "metadata": {"unit": "unit_1", "content_type": "exercise"},
    },
    {
        "id": "c3",
        "text": "Fundamental rights concept two under different unit.",
        "embedding": [0.98, 0.02],
        "metadata": {"unit": "unit_2", "content_type": "concept"},
    },
    {
        "id": "c4",
        "text": "Fundamental rights exercise example two for citizens again.",
        "embedding": [0.97, 0.03],
        "metadata": {"unit": "unit_2", "content_type": "exercise"},
    },
]


def _build_bm25_index() -> BM25Index:
    corpus = [IndexedChunk(id=c["id"], text=c["text"], metadata=c["metadata"]) for c in _CHUNKS]
    return BM25Index(corpus=corpus)


def _build_vector_index() -> ChromaVectorIndex:
    client = chromadb.EphemeralClient()
    index = ChromaVectorIndex(persist_dir="unused", collection_name="consistency_test", client=client)
    client.get_or_create_collection("consistency_test").add(
        ids=[c["id"] for c in _CHUNKS],
        embeddings=[c["embedding"] for c in _CHUNKS],
        documents=[c["text"] for c in _CHUNKS],
        metadatas=[c["metadata"] for c in _CHUNKS],
    )
    return index


def _bm25_ids(metadata_filter: MetadataFilter | None) -> set[str]:
    results = _build_bm25_index().search(["rights"], top_k=10, metadata_filter=metadata_filter)
    return {r.chunk_id for r in results}


def _vector_ids(metadata_filter: MetadataFilter | None) -> set[str]:
    results = _build_vector_index().search([1.0, 0.0], top_k=10, metadata_filter=metadata_filter)
    return {r.chunk_id for r in results}


def test_no_filter_agrees_across_engines():
    assert _bm25_ids(None) == _vector_ids(None) == {"c1", "c2", "c3", "c4"}


def test_empty_filter_agrees_across_engines():
    empty = MetadataFilter()
    assert _bm25_ids(empty) == _vector_ids(empty) == {"c1", "c2", "c3", "c4"}


def test_single_field_filter_agrees_across_engines():
    metadata_filter = MetadataFilter(equals={"unit": "unit_1"})
    assert _bm25_ids(metadata_filter) == _vector_ids(metadata_filter) == {"c1", "c2"}


def test_multi_field_and_filter_agrees_across_engines():
    metadata_filter = MetadataFilter(equals={"unit": "unit_2", "content_type": "exercise"})
    assert _bm25_ids(metadata_filter) == _vector_ids(metadata_filter) == {"c4"}


def test_non_matching_filter_agrees_across_engines():
    metadata_filter = MetadataFilter(equals={"unit": "unit_3"})
    assert _bm25_ids(metadata_filter) == _vector_ids(metadata_filter) == set()


def test_is_in_filter_agrees_across_engines():
    """OR within one key: Chroma's native `$in` and the Python-side
    `matches()` must admit exactly the same chunk ids."""
    metadata_filter = MetadataFilter(is_in={"unit": ("unit_1", "unit_2")})
    assert _bm25_ids(metadata_filter) == _vector_ids(metadata_filter) == {"c1", "c2", "c3", "c4"}

    narrower = MetadataFilter(is_in={"unit": ("unit_2",)})
    assert _bm25_ids(narrower) == _vector_ids(narrower) == {"c3", "c4"}


def test_equals_combined_with_is_in_agrees_across_engines():
    metadata_filter = MetadataFilter(equals={"content_type": "concept"}, is_in={"unit": ("unit_1", "unit_2")})
    assert _bm25_ids(metadata_filter) == _vector_ids(metadata_filter) == {"c1", "c3"}


def test_non_matching_is_in_filter_agrees_across_engines():
    metadata_filter = MetadataFilter(is_in={"unit": ("unit_9",)})
    assert _bm25_ids(metadata_filter) == _vector_ids(metadata_filter) == set()
