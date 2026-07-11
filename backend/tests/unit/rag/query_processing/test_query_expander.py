from domain.entities.processed_query import ProcessedQuery
from rag.query_processing.query_expander import QueryExpander


def _query(keywords: tuple[str, ...]) -> ProcessedQuery:
    text = " ".join(keywords)
    return ProcessedQuery(original_query=text, normalized_query=text, keywords=keywords)


def test_no_keywords_returns_empty_tuple():
    assert QueryExpander().expand(_query(())) == ()


def test_unknown_keyword_returns_empty_tuple():
    assert QueryExpander().expand(_query(("photosynthesis", "chlorophyll"))) == ()


def test_empty_expansion_rules_disables_expansion_entirely():
    """The exact mechanism api/v1/dependencies/{study,tests}.py rely on to
    honor `retrieval_query_expansion_enabled=False`: an empty rules dict
    means every keyword lookup misses, so expand() always returns ()."""
    expander = QueryExpander(expansion_rules={})

    assert expander.expand(_query(("state",))) == ()
    assert expander.expand(_query(("democracy", "rights"))) == ()


def test_known_keyword_expands_to_its_related_terms():
    result = QueryExpander().expand(_query(("state",)))

    assert result == ("government", "population", "territory", "sovereignty", "nation")


def test_known_keyword_with_multi_word_expansions():
    result = QueryExpander().expand(_query(("democracy",)))

    assert result == (
        "representative democracy",
        "direct democracy",
        "political participation",
        "public opinion",
    )


def test_multiple_matched_keywords_combine_expansions_in_first_seen_order():
    result = QueryExpander().expand(_query(("state", "democracy")))

    assert result[:5] == ("government", "population", "territory", "sovereignty", "nation")
    assert "representative democracy" in result


def test_duplicate_expansion_terms_across_keywords_are_not_repeated():
    # both "constitution" and "federalism" could plausibly share a term in a
    # richer table; verify the mechanism itself dedupes rather than relying
    # on the current default table happening to have no overlap.
    expander = QueryExpander(expansion_rules={"a": ("shared", "x"), "b": ("shared", "y")})

    result = expander.expand(_query(("a", "b")))

    assert result == ("shared", "x", "y")


def test_expansion_term_already_present_as_a_keyword_is_not_duplicated():
    expander = QueryExpander(expansion_rules={"state": ("government", "population")})

    result = expander.expand(_query(("state", "government")))

    assert result == ("population",)


def test_matching_is_case_insensitive_on_the_keyword():
    # ProcessedQuery.keywords are already lowercase in practice, but the
    # expander's own lookup shouldn't silently depend on that.
    expander = QueryExpander(expansion_rules={"state": ("population",)})

    assert expander.expand(_query(("STATE",))) == ("population",)
    assert expander.expand(_query(("State",))) == ("population",)


def test_custom_expansion_rules_override_defaults():
    expander = QueryExpander(expansion_rules={"economy": ("inflation", "gdp")})

    assert expander.expand(_query(("economy",))) == ("inflation", "gdp")
    assert expander.expand(_query(("state",))) == ()  # default table not consulted when overridden


def test_expand_does_not_mutate_the_input_processed_query():
    query = _query(("state",))
    original_keywords = query.keywords

    QueryExpander().expand(query)

    assert query.keywords == original_keywords
    assert query.keywords is original_keywords


def test_deterministic_same_input_produces_same_output():
    expander = QueryExpander()
    query = _query(("state", "democracy"))

    assert expander.expand(query) == expander.expand(query)
