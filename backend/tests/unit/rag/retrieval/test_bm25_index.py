from domain.entities.indexed_chunk import IndexedChunk
from domain.entities.metadata_filter import MetadataFilter
from rag.retrieval.bm25_index import BM25Index

_CORPUS = [
    IndexedChunk(id="c1", text="Fundamental rights are protected under the constitution.",
                 metadata={"unit": "unit_1", "content_type": "concept"}),
    IndexedChunk(id="c2", text="Fundamental rights exercise example one for citizens.",
                 metadata={"unit": "unit_1", "content_type": "exercise"}),
    IndexedChunk(id="c3", text="Fundamental rights concept two under different unit.",
                 metadata={"unit": "unit_2", "content_type": "concept"}),
    IndexedChunk(id="c4", text="Fundamental rights exercise example two for citizens again.",
                 metadata={"unit": "unit_2", "content_type": "exercise"}),
]


def _ids(results) -> set[str]:
    return {result.chunk_id for result in results}


def test_no_filter_returns_all_matching_keywords():
    index = BM25Index(corpus=_CORPUS)

    results = index.search(["rights"], top_k=10)

    assert _ids(results) == {"c1", "c2", "c3", "c4"}


def test_empty_filter_behaves_like_no_filter():
    index = BM25Index(corpus=_CORPUS)

    with_none = index.search(["rights"], top_k=10, metadata_filter=None)
    with_empty = index.search(["rights"], top_k=10, metadata_filter=MetadataFilter())

    assert _ids(with_none) == _ids(with_empty) == {"c1", "c2", "c3", "c4"}


def test_single_field_filter_restricts_results():
    index = BM25Index(corpus=_CORPUS)

    results = index.search(["rights"], top_k=10, metadata_filter=MetadataFilter(equals={"unit": "unit_1"}))

    assert _ids(results) == {"c1", "c2"}


def test_multi_field_and_filter_restricts_to_single_match():
    index = BM25Index(corpus=_CORPUS)

    metadata_filter = MetadataFilter(equals={"unit": "unit_1", "content_type": "exercise"})
    results = index.search(["rights"], top_k=10, metadata_filter=metadata_filter)

    assert _ids(results) == {"c2"}


def test_filter_does_not_reduce_top_k_when_more_matches_exist_further_down():
    index = BM25Index(corpus=_CORPUS)

    # Only c1/c3 are "concept" chunks; top_k=1 must still surface one of them
    # instead of stopping early because higher-ranked non-matching chunks were skipped.
    results = index.search(["rights"], top_k=1, metadata_filter=MetadataFilter(equals={"content_type": "concept"}))

    assert len(results) == 1
    assert results[0].chunk_id in {"c1", "c3"}


def test_backward_compatible_when_metadata_filter_omitted():
    index = BM25Index(corpus=_CORPUS)

    positional_style = index.search(["rights"], 10)

    assert _ids(positional_style) == {"c1", "c2", "c3", "c4"}
