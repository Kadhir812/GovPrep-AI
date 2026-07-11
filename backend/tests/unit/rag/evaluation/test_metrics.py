import math

import pytest

from rag.evaluation.metrics import dcg_at_k, ndcg_at_k, recall_at_k, reciprocal_rank


class TestRecallAtK:
    def test_no_relevant_ids_returns_zero(self):
        assert recall_at_k(("a", "b"), set(), k=5) == 0.0

    def test_non_positive_k_returns_zero(self):
        assert recall_at_k(("a", "b"), {"a"}, k=0) == 0.0
        assert recall_at_k(("a", "b"), {"a"}, k=-1) == 0.0

    def test_partial_hit_within_k(self):
        # top-2 of (a, b, c) is (a, b); relevant = {a, c} -> 1 of 2 found
        assert recall_at_k(("a", "b", "c"), {"a", "c"}, k=2) == 0.5

    def test_full_hit_when_k_covers_all_relevant(self):
        assert recall_at_k(("a", "b", "c"), {"a", "c"}, k=3) == 1.0

    def test_no_overlap_returns_zero(self):
        assert recall_at_k(("a", "b"), {"z"}, k=5) == 0.0

    def test_k_larger_than_retrieved_list_is_safe(self):
        assert recall_at_k(("a",), {"a", "z"}, k=100) == 0.5


class TestReciprocalRank:
    def test_no_relevant_ids_returns_zero(self):
        assert reciprocal_rank(("a", "b"), set()) == 0.0

    def test_first_result_relevant(self):
        assert reciprocal_rank(("a", "b", "c"), {"a"}) == 1.0

    def test_second_result_relevant(self):
        assert reciprocal_rank(("a", "b", "c"), {"b"}) == 0.5

    def test_third_result_relevant(self):
        assert reciprocal_rank(("a", "b", "c"), {"c"}) == pytest.approx(1 / 3)

    def test_nothing_relevant_found_returns_zero(self):
        assert reciprocal_rank(("a", "b"), {"z"}) == 0.0


class TestDcgAtK:
    def test_non_positive_k_returns_zero(self):
        assert dcg_at_k(("a",), {"a": 1}, k=0) == 0.0

    def test_binary_relevance_matches_hand_computed_value(self):
        # rank1 a (rel=1) -> 1/log2(2)=1.0 ; rank2 b (rel=0) -> skipped ;
        # rank3 c (rel=1) -> 1/log2(4)=0.5
        result = dcg_at_k(("a", "b", "c"), {"a": 1, "c": 1}, k=3)
        assert result == pytest.approx(1.0 + 1.0 / math.log2(4))

    def test_graded_relevance_scales_the_gain(self):
        result = dcg_at_k(("a",), {"a": 3}, k=1)
        assert result == pytest.approx(3.0)

    def test_missing_ids_default_to_zero_relevance(self):
        assert dcg_at_k(("a", "b"), {}, k=2) == 0.0

    def test_non_positive_relevance_is_treated_as_not_relevant(self):
        assert dcg_at_k(("a",), {"a": 0}, k=1) == 0.0


class TestNdcgAtK:
    def test_perfect_ranking_scores_one(self):
        # both relevant ids occupy the first two positions - ideal ordering
        result = ndcg_at_k(("a", "c", "b"), {"a": 1, "c": 1}, k=3)
        assert result == pytest.approx(1.0)

    def test_worse_ranking_scores_below_one(self):
        perfect = ndcg_at_k(("a", "c", "b"), {"a": 1, "c": 1}, k=3)
        worse = ndcg_at_k(("b", "a", "c"), {"a": 1, "c": 1}, k=3)
        assert 0.0 < worse < perfect

    def test_hand_computed_worse_ranking_value(self):
        # dcg: rank1 b (rel=0) skip; rank2 a (rel=1) -> 1/log2(3); rank3 c (rel=1) -> 1/log2(4)
        # ideal_dcg (best case, both relevant first): 1/log2(2) + 1/log2(3)
        expected_dcg = 1.0 / math.log2(3) + 1.0 / math.log2(4)
        expected_ideal = 1.0 / math.log2(2) + 1.0 / math.log2(3)
        result = ndcg_at_k(("b", "a", "c"), {"a": 1, "c": 1}, k=3)
        assert result == pytest.approx(expected_dcg / expected_ideal)

    def test_no_positive_relevance_anywhere_returns_zero_not_a_crash(self):
        assert ndcg_at_k(("a", "b"), {}, k=5) == 0.0
        assert ndcg_at_k(("a", "b"), {"a": 0, "b": 0}, k=5) == 0.0

    def test_nothing_retrieved_relevant_scores_zero(self):
        assert ndcg_at_k(("x", "y"), {"a": 1}, k=5) == 0.0
