from domain.entities.scored_chunk import ScoredChunk
from rag.citations.citation_generator import CitationGenerator


def _chunk(chunk_id: str, metadata: dict) -> ScoredChunk:
    return ScoredChunk(chunk_id=chunk_id, text="body text", metadata=metadata, score=1.0)


class TestBookUnitSectionPagesHierarchy:
    """The requested display: Book -> Unit -> Section -> Pages, built from
    metadata each chunk already carries - no new metadata field."""

    def test_full_metadata_produces_the_requested_example_exactly(self):
        chunk = _chunk(
            "c1",
            {
                "document_id": "doc-1",
                "unit": "unit_2_political_theory",
                "section": "2.2_essential_elements_of_state",
                "heading": "Essential Elements of State",
                "page_start": 21,
                "page_end": 23,
            },
        )

        [citation] = CitationGenerator().generate([chunk], document_names={"doc-1": "Political Science"})

        assert citation.document_name == "Political Science"
        assert citation.unit == "Unit 2"
        assert citation.section == "Section 2.2"
        assert citation.page == "Pages 21-23"

    def test_single_page_uses_singular_form(self):
        chunk = _chunk("c1", {"unit": "unit_1", "section": "1.1_x", "page_start": 5, "page_end": 5})

        [citation] = CitationGenerator().generate([chunk])

        assert citation.page == "Page 5"

    def test_bare_numeric_unit_without_label_word_still_formats_as_unit_n(self):
        # a unit value that (unusually) had no "UNIT" word in the source heading
        chunk = _chunk("c1", {"unit": "2", "section": ""})

        [citation] = CitationGenerator().generate([chunk])

        assert citation.unit == "Unit 2"


class TestRawLiveIngestionMetadataShape:
    """DocumentIngestionPipeline._build_vector_metadata (the LIVE ingestion
    path, unlike contextual_embedding.py's build_chunk_metadata used only by
    the offline eval scripts) stores chunk.unit/chunk.section RAW - original
    spacing and casing, no underscore-joining or lowercasing at all - e.g.
    "UNIT 2 State", "2.2 Essential Elements of State". Confirmed against a
    real uploaded textbook's stored Chroma metadata: citations were
    rendering as "Unit 2 state" / "2.2 essential elements of state" (only
    the first character capitalized, no "Section" label) instead of "Unit 2"
    / "Section 2.2", because the identifier extraction only split on "_"."""

    def test_raw_unit_with_spaces_extracts_the_identifier(self):
        chunk = _chunk("c1", {"unit": "UNIT 2 State", "section": ""})

        [citation] = CitationGenerator().generate([chunk])

        assert citation.unit == "Unit 2"

    def test_raw_section_with_spaces_extracts_the_identifier(self):
        chunk = _chunk("c1", {"section": "2.2 Essential Elements of State"})

        [citation] = CitationGenerator().generate([chunk])

        assert citation.section == "Section 2.2"

    def test_raw_unit_and_section_together_match_the_requested_example(self):
        chunk = _chunk(
            "c1",
            {
                "document_id": "doc-1",
                "unit": "UNIT 2 State",
                "section": "2.2 Essential Elements of State",
                "page_start": 21,
                "page_end": 23,
            },
        )

        [citation] = CitationGenerator().generate([chunk], document_names={"doc-1": "Political Science"})

        assert citation.document_name == "Political Science"
        assert citation.unit == "Unit 2"
        assert citation.section == "Section 2.2"
        assert citation.page == "Pages 21-23"

    def test_raw_value_with_no_identifier_is_humanized_word_by_word(self):
        # Previously fell back to str.capitalize() on the whole phrase,
        # producing "Front matter" (only the first letter capitalized) -
        # must title-case each word instead.
        chunk = _chunk("c1", {"unit": "FRONT MATTER"})

        [citation] = CitationGenerator().generate([chunk])

        assert citation.unit == "Front Matter"

    def test_single_word_raw_section_like_glossary_passes_through_capitalized(self):
        chunk = _chunk("c1", {"section": "Glossary"})

        [citation] = CitationGenerator().generate([chunk])

        assert citation.section == "Glossary"


class TestSectionFallback:
    def test_missing_section_falls_back_to_raw_heading_text(self):
        chunk = _chunk("c1", {"unit": "unit_2", "section": "", "heading": "John Locke's Theory of Consent"})

        [citation] = CitationGenerator().generate([chunk])

        assert citation.section == "John Locke's Theory of Consent"

    def test_missing_section_and_heading_yields_none(self):
        chunk = _chunk("c1", {"unit": "unit_2"})

        [citation] = CitationGenerator().generate([chunk])

        assert citation.section is None

    def test_section_without_a_clean_identifier_is_humanized_instead_of_dropped(self):
        chunk = _chunk("c1", {"section": "appendix_a_glossary"})

        [citation] = CitationGenerator().generate([chunk])

        assert citation.section == "Appendix A Glossary"


class TestUnitFallback:
    def test_missing_unit_yields_none(self):
        chunk = _chunk("c1", {"section": "1.1_x"})

        [citation] = CitationGenerator().generate([chunk])

        assert citation.unit is None

    def test_unit_without_a_clean_identifier_is_humanized_instead_of_dropped(self):
        chunk = _chunk("c1", {"unit": "front_matter"})

        [citation] = CitationGenerator().generate([chunk])

        assert citation.unit == "Front Matter"


class TestDocumentNameResolution:
    def test_unresolvable_document_id_falls_back_to_unknown_document(self):
        chunk = _chunk("c1", {"document_id": "missing-doc"})

        [citation] = CitationGenerator().generate([chunk], document_names={"other-doc": "Some Book"})

        assert citation.document_name == "Unknown document"

    def test_no_document_names_argument_yields_unknown_document_for_every_chunk(self):
        chunks = [_chunk("c1", {"document_id": "doc-1"}), _chunk("c2", {"document_id": "doc-2"})]

        citations = CitationGenerator().generate(chunks)

        assert all(c.document_name == "Unknown document" for c in citations)

    def test_multiple_documents_resolved_independently_per_chunk(self):
        chunks = [_chunk("c1", {"document_id": "doc-1"}), _chunk("c2", {"document_id": "doc-2"})]

        citations = CitationGenerator().generate(chunks, document_names={"doc-1": "Book A", "doc-2": "Book B"})

        assert citations[0].document_name == "Book A"
        assert citations[1].document_name == "Book B"


class TestPageFallback:
    def test_missing_page_fields_yield_unknown_page(self):
        chunk = _chunk("c1", {})

        [citation] = CitationGenerator().generate([chunk])

        assert citation.page == "Unknown page"


class TestOverallContract:
    def test_empty_chunks_returns_empty_list(self):
        assert CitationGenerator().generate([]) == []

    def test_one_citation_per_chunk_always_no_filtering(self):
        chunks = [_chunk("c1", {}), _chunk("c2", {}), _chunk("c3", {})]

        citations = CitationGenerator().generate(chunks)

        assert len(citations) == 3
        assert [c.chunk_id for c in citations] == ["c1", "c2", "c3"]
