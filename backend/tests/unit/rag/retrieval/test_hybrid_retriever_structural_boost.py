import logging

from domain.entities.processed_query import ProcessedQuery
from domain.entities.scored_chunk import ScoredChunk
from domain.interfaces.keyword_index import IKeywordIndex
from domain.interfaces.vector_index import IVectorIndex
from rag.retrieval.hybrid_retriever import HybridRetriever

_LOCKE_CHUNK = ScoredChunk(
    chunk_id="locke",
    text="John Locke argued that political authority arises from the consent of the governed.",
    metadata={"heading": "John Locke's Theory", "section": "unit_2_western_political_thinkers", "unit": "unit_2"},
    score=0.0,
)
_OTHER_CHUNK = ScoredChunk(
    chunk_id="other",
    text="Fundamental Duties were added by the 42nd Amendment.",
    metadata={"heading": "Fundamental Duties", "section": "unit_3_fundamental_duties", "unit": "unit_3"},
    score=0.0,
)
_STATE_ELEMENTS_CHUNK = ScoredChunk(
    chunk_id="state_elements",
    text="A State is generally understood to have population, territory, government and sovereignty.",
    metadata={"heading": "Essential Elements of State", "section": "unit_2_essential_elements_of_state", "unit": "unit_2"},
    score=0.0,
)

# Same rank order (locke first, other second, state_elements last) in BOTH
# vector and keyword search - state_elements has the weakest unboosted fused
# RRF score of the three, by construction.
_RANKED_CANDIDATES = [_LOCKE_CHUNK, _OTHER_CHUNK, _STATE_ELEMENTS_CHUNK]


class _FixedVectorIndex(IVectorIndex):
    def search(self, query_embedding, top_k, metadata_filter=None):
        return list(_RANKED_CANDIDATES)

    def get_all(self):
        return []

    def count(self):
        return len(_RANKED_CANDIDATES)


class _FixedKeywordIndex(IKeywordIndex):
    def search(self, keywords, top_k, metadata_filter=None):
        return list(_RANKED_CANDIDATES)


def _query() -> ProcessedQuery:
    return ProcessedQuery(original_query="elements of state", normalized_query="elements of state", keywords=("elements", "state"))


def _retriever(structural_boost_weight: float = 0.05) -> HybridRetriever:
    return HybridRetriever(
        vector_index=_FixedVectorIndex(),
        keyword_index=_FixedKeywordIndex(),
        structural_boost_weight=structural_boost_weight,
    )


def test_structurally_relevant_chunk_outranks_a_better_ranked_but_irrelevant_one():
    """The scenario from the requirements: "Essential Elements of State" has
    the weakest unboosted RRF rank of the three candidates here, yet must
    outrank "John Locke" (and "Fundamental Duties") once heading/section
    overlap with the query is taken into account."""
    results = _retriever().retrieve(_query(), query_embedding=[1.0, 0.0], top_k=3)

    assert [r.chunk_id for r in results] == ["state_elements", "locke", "other"]


def test_structural_boost_can_promote_a_chunk_past_the_top_k_cut():
    """With top_k=1, the unboosted winner would be "locke" (best fused RRF
    rank); the structurally-relevant chunk must win instead, proving the
    boost is applied before the top_k truncation, not after."""
    results = _retriever().retrieve(_query(), query_embedding=[1.0, 0.0], top_k=1)

    assert [r.chunk_id for r in results] == ["state_elements"]


def test_zero_structural_boost_weight_reproduces_original_unboosted_rrf_order():
    """structural_boost_weight=0.0 must be equivalent to no boosting at all -
    the pre-existing pure-RRF order (locke, other, state_elements, by
    construction of the fixture) is preserved."""
    results = _retriever(structural_boost_weight=0.0).retrieve(_query(), query_embedding=[1.0, 0.0], top_k=3)

    assert [r.chunk_id for r in results] == ["locke", "other", "state_elements"]


def test_boost_is_additive_and_bounded_by_the_configured_weight():
    weight = 0.05
    unboosted = _retriever(structural_boost_weight=0.0).retrieve(_query(), query_embedding=[1.0, 0.0], top_k=3)
    boosted = _retriever(structural_boost_weight=weight).retrieve(_query(), query_embedding=[1.0, 0.0], top_k=3)

    unboosted_by_id = {r.chunk_id: r.score for r in unboosted}
    boosted_by_id = {r.chunk_id: r.score for r in boosted}

    # locke/other have zero structural overlap with "elements of state" -> unaffected.
    assert boosted_by_id["locke"] == unboosted_by_id["locke"]
    assert boosted_by_id["other"] == unboosted_by_id["other"]

    # state_elements' heading gives jaccard({"elements","state"}, {"essential","elements","of","state"}) == 0.5
    added = boosted_by_id["state_elements"] - unboosted_by_id["state_elements"]
    assert round(added, 6) == round(weight * 0.5, 6)
    assert added <= weight  # bounded: additive boost can never exceed weight * 1.0


def test_debug_log_records_base_boost_and_final_score(caplog):
    with caplog.at_level(logging.DEBUG, logger="rag.retrieval.hybrid_retriever"):
        _retriever().retrieve(_query(), query_embedding=[1.0, 0.0], top_k=3)

    state_elements_records = [r for r in caplog.records if "state_elements" in r.getMessage()]
    assert state_elements_records, "expected a debug log line for the state_elements chunk"

    message = state_elements_records[0].getMessage()
    assert "base_score=" in message
    assert "structural_score=" in message
    assert "boost=" in message
    assert "final_score=" in message
