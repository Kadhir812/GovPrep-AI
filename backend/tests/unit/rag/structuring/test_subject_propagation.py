"""End-to-end subject propagation: ParsedDocument -> DocumentStructurer
(subject assignment) -> RecursiveChunker (chunk.subject) -> ingestion vector
metadata (Chroma; BM25's corpus metadata is read back from Chroma via
IVectorIndex.get_all(), so it inherits whatever is asserted here)."""

import uuid
from datetime import UTC, datetime

from domain.entities.chunk import Chunk
from domain.entities.document import Document, DocumentSource, DocumentStatus
from domain.entities.parsed_document import DocumentMetadata, ParsedDocument, ParsedPage
from rag.chunking.recursive_chunker import RecursiveChunker
from rag.structuring.document_structurer import DocumentStructurer
from services.knowledge_base.ingestion_pipeline import DocumentIngestionPipeline

_TOC_PAGE = (
    "CONTENTS\n"
    "\n"
    "HISTORY\n"
    "1. Ancient Civilizations 1\n"
    "2. Great Thinkers 12\n"
    "GEOGRAPHY\n"
    "1. Maps and Landforms 25\n"
    "2. The Universe 33\n"
    "CIVICS\n"
    "1. Local Government 40\n"
    "2. Understanding Democracy 47\n"
    "ECONOMICS\n"
    "1. Basic Economic Activities 55\n"
    "2. Wants and Needs 60"
)

_HISTORY_DIVIDER_PAGE = "HISTORY"

_HISTORY_UNIT_PAGE = (
    "UNIT 1 Ancient Civilizations\n"
    "\n"
    "Ancient people settled near great rivers and built the first cities.\n"
    "Their granaries, seals, and street grids reveal organized public life."
)

_GEOGRAPHY_DIVIDER_PAGE = "GEOGRAPHY"

_GEOGRAPHY_UNIT_PAGE = (
    "UNIT 1 Maps and Landforms\n"
    "\n"
    "Maps represent the physical world at a reduced scale for careful study.\n"
    "Symbols, scales, and directions let a reader interpret any landscape."
)


def _parsed_document(filename: str, page_texts: list[str]) -> ParsedDocument:
    return ParsedDocument(
        metadata=DocumentMetadata(filename=filename, file_type="pdf", total_pages=len(page_texts)),
        pages=[ParsedPage(number=index + 1, text=text, headings=[]) for index, text in enumerate(page_texts)],
    )


def _document(filename: str) -> Document:
    now = datetime.now(UTC)
    return Document(
        id=uuid.uuid4(),
        title=filename,
        filename=filename,
        file_type="pdf",
        source=DocumentSource.UPLOAD,
        language="en",
        uploaded_at=now,
        updated_at=now,
        status=DocumentStatus.PROCESSING,
        hash="hash",
        total_pages=5,
    )


def test_multi_subject_book_chunks_carry_divider_derived_subjects():
    parsed = _parsed_document(
        "Std_6_Social_Science_Term_1.pdf",
        [_TOC_PAGE, _HISTORY_DIVIDER_PAGE, _HISTORY_UNIT_PAGE, _GEOGRAPHY_DIVIDER_PAGE, _GEOGRAPHY_UNIT_PAGE],
    )

    chunks = RecursiveChunker().chunk(parsed)

    assert chunks, "expected the synthetic book to produce chunks"
    subjects_by_unit = {chunk.unit: chunk.subject for chunk in chunks if chunk.unit}
    assert subjects_by_unit["UNIT 1 Ancient Civilizations"] == "history"
    assert subjects_by_unit["UNIT 1 Maps and Landforms"] == "geography"
    # Front matter (TOC, before the first divider) keeps the book-level subject.
    front_matter_subjects = {chunk.subject for chunk in chunks if not chunk.unit}
    assert front_matter_subjects <= {"social science"}
    # The blanket guarantee: no chunk anywhere is missing a subject.
    assert all(chunk.subject for chunk in chunks)


def test_single_subject_book_chunks_all_carry_the_book_subject():
    parsed = _parsed_document(
        "Class_11_Political_Science_English_2024_Edition.pdf",
        [
            "UNIT 1 Understanding the State\n\nThe state has four elements: population, territory, government, sovereignty.",
            "UNIT 2 Understanding Democracy\n\nDemocracy rests on political equality and popular sovereignty.",
        ],
    )

    chunks = RecursiveChunker().chunk(parsed)

    assert chunks
    assert {chunk.subject for chunk in chunks} == {"political science"}


def test_vector_metadata_contains_the_chunk_subject():
    parsed = _parsed_document(
        "Std_6_Social_Science_Term_1.pdf",
        [_TOC_PAGE, _HISTORY_DIVIDER_PAGE, _HISTORY_UNIT_PAGE, _GEOGRAPHY_DIVIDER_PAGE, _GEOGRAPHY_UNIT_PAGE],
    )
    chunks = RecursiveChunker().chunk(parsed)
    document = _document("Std_6_Social_Science_Term_1.pdf")

    metadatas = [DocumentIngestionPipeline._build_vector_metadata(document, chunk) for chunk in chunks]

    assert all(metadata["subject"] for metadata in metadatas)
    assert {metadata["subject"] for metadata in metadatas} == {"social science", "history", "geography"}


def test_vector_metadata_subject_falls_back_to_general_for_untagged_chunks():
    """A Chunk built outside the real structuring path (subject left at its
    default) must still never produce empty subject metadata."""
    chunk = Chunk(
        index=0,
        text="text",
        embed_text="text",
        unit=None,
        section=None,
        heading=None,
        heading_path=(),
        content_type="concept",
        page_start=1,
        page_end=1,
        token_count=1,
    )

    metadata = DocumentIngestionPipeline._build_vector_metadata(_document("x.pdf"), chunk)

    assert metadata["subject"] == "general"
