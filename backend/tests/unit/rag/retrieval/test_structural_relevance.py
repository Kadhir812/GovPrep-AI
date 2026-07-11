from rag.retrieval.structural_relevance import structural_relevance_score


def test_no_keywords_returns_zero():
    assert structural_relevance_score((), {"heading": "Essential Elements of State"}) == 0.0


def test_no_metadata_overlap_returns_zero():
    keywords = ("photosynthesis", "chlorophyll")
    metadata = {"heading": "Essential Elements of State", "section": "unit_1_essential_elements_of_state", "unit": "unit_1"}

    assert structural_relevance_score(keywords, metadata) == 0.0


def test_missing_or_empty_metadata_fields_are_skipped_without_error():
    keywords = ("state",)
    metadata = {"heading": "", "section": None, "unit": ""}

    assert structural_relevance_score(keywords, metadata) == 0.0


def test_full_heading_overlap_scores_high():
    keywords = ("elements", "state")
    metadata = {"heading": "Essential Elements of State", "section": "", "unit": ""}

    score = structural_relevance_score(keywords, metadata)

    # tokens("Essential Elements of State") = {"essential","elements","of","state"}
    # jaccard({"elements","state"}, {"essential","elements","of","state"}) = 2/4
    assert round(score, 4) == 0.5


def test_generic_document_structure_words_and_numbers_are_stripped():
    """"unit"/"section" as literal words, and numbering fragments, are schema
    artifacts baked into the normalized metadata value - not real content -
    so they must not inflate overlap just because a query happens to contain
    the word "unit" or a number."""
    keywords = ("unit", "2")
    metadata = {"heading": "", "section": "", "unit": "unit_2"}

    # after stripping "unit" and "2", the unit field has no content tokens left
    assert structural_relevance_score(keywords, metadata) == 0.0


def test_case_insensitive_matching():
    keywords = ("STATE", "Elements")
    metadata = {"heading": "essential elements of state", "section": "", "unit": ""}

    assert structural_relevance_score(keywords, metadata) > 0.0


class TestPrecedenceOverAccumulationOrMax:
    """The requirement is explicit: precedence for the most specific field,
    not summing every level's overlap and not simply taking the maximum
    across all three fields either."""

    def test_heading_match_wins_even_when_section_would_score_higher(self):
        keywords = ("state",)
        metadata = {
            # heading gives a weaker (but still nonzero) score...
            "heading": "state and its features",
            # ...while section, if it were considered, would give a perfect 1.0 -
            # precedence must still pick heading's (lower) score, not this.
            "section": "state",
            "unit": "",
        }

        heading_only_expected = structural_relevance_score(keywords, {"heading": metadata["heading"]})
        result = structural_relevance_score(keywords, metadata)

        assert result == heading_only_expected
        assert result != 1.0  # would be 1.0 if section (or a max-across-fields rule) had won instead

    def test_falls_back_to_section_when_heading_has_no_overlap(self):
        keywords = ("state",)
        metadata = {"heading": "john locke", "section": "essential elements of state", "unit": ""}

        result = structural_relevance_score(keywords, metadata)

        assert result > 0.0

    def test_falls_back_to_unit_when_heading_and_section_have_no_overlap(self):
        keywords = ("theory",)
        metadata = {"heading": "john locke", "section": "essential elements of state", "unit": "unit_2_political_theory"}

        result = structural_relevance_score(keywords, metadata)

        assert result > 0.0

    def test_score_is_not_the_sum_of_all_three_fields(self):
        """If every field independently overlapped, a summing rule would
        exceed 1.0; the Jaccard-based precedence rule never can."""
        keywords = ("state", "essential", "elements")
        metadata = {
            "heading": "essential elements of state",
            "section": "essential elements of state",
            "unit": "essential elements of state",
        }

        result = structural_relevance_score(keywords, metadata)

        assert 0.0 < result <= 1.0


def test_locke_chunk_scores_zero_against_elements_of_state_query():
    """The scenario from the requirements: a "John Locke" chunk should not
    receive any structural boost for an "Elements of State" question."""
    keywords = ("elements", "state")
    metadata = {"heading": "John Locke's Theory", "section": "unit_2_western_political_thinkers", "unit": "unit_2"}

    assert structural_relevance_score(keywords, metadata) == 0.0
