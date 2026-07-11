from domain.entities.metadata_filter import MetadataFilter


def test_empty_filter_matches_everything():
    metadata_filter = MetadataFilter()

    assert metadata_filter.matches({}) is True
    assert metadata_filter.matches({"unit": "unit_1", "content_type": "concept"}) is True


def test_single_field_filter_matches_only_equal_value():
    metadata_filter = MetadataFilter(equals={"unit": "unit_1"})

    assert metadata_filter.matches({"unit": "unit_1", "content_type": "concept"}) is True
    assert metadata_filter.matches({"unit": "unit_2", "content_type": "concept"}) is False


def test_single_field_filter_requires_key_to_be_present():
    metadata_filter = MetadataFilter(equals={"unit": "unit_1"})

    assert metadata_filter.matches({"content_type": "concept"}) is False


def test_multi_field_filter_requires_all_fields_to_match():
    metadata_filter = MetadataFilter(equals={"unit": "unit_1", "content_type": "exercise"})

    assert metadata_filter.matches({"unit": "unit_1", "content_type": "exercise"}) is True
    # only one of the two fields matches - AND semantics must reject this
    assert metadata_filter.matches({"unit": "unit_1", "content_type": "concept"}) is False
    assert metadata_filter.matches({"unit": "unit_2", "content_type": "exercise"}) is False


def test_is_in_filter_matches_any_listed_value():
    metadata_filter = MetadataFilter(is_in={"document_id": ("doc-a", "doc-b")})

    assert metadata_filter.matches({"document_id": "doc-a"}) is True
    assert metadata_filter.matches({"document_id": "doc-b"}) is True
    assert metadata_filter.matches({"document_id": "doc-c"}) is False


def test_is_in_filter_requires_key_to_be_present():
    metadata_filter = MetadataFilter(is_in={"document_id": ("doc-a",)})

    assert metadata_filter.matches({"unit": "unit_1"}) is False


def test_equals_and_is_in_combine_with_and_semantics():
    metadata_filter = MetadataFilter(
        equals={"content_type": "concept"}, is_in={"document_id": ("doc-a", "doc-b")}
    )

    assert metadata_filter.matches({"content_type": "concept", "document_id": "doc-a"}) is True
    # right document, wrong content_type - AND semantics must reject this
    assert metadata_filter.matches({"content_type": "exercise", "document_id": "doc-a"}) is False
    # right content_type, unlisted document
    assert metadata_filter.matches({"content_type": "concept", "document_id": "doc-c"}) is False


def test_is_empty_only_when_both_dicts_are_empty():
    assert MetadataFilter().is_empty() is True
    assert MetadataFilter(equals={"unit": "unit_1"}).is_empty() is False
    assert MetadataFilter(is_in={"document_id": ("doc-a",)}).is_empty() is False


def test_without_removes_key_from_both_dicts_and_keeps_the_rest():
    metadata_filter = MetadataFilter(
        equals={"content_type": "glossary"}, is_in={"document_id": ("doc-a", "doc-b")}
    )

    relaxed = metadata_filter.without("content_type")

    assert relaxed == MetadataFilter(is_in={"document_id": ("doc-a", "doc-b")})


def test_without_returns_none_when_nothing_remains():
    metadata_filter = MetadataFilter(equals={"content_type": "glossary"})

    assert metadata_filter.without("content_type") is None
