"""Table chunk creation: metadata propagation from the enclosing section
(subject/unit/section/heading/pages), dedicated content_type, markdown text +
plain-text embed body, and downstream compatibility (vector metadata,
contextual embed header, BM25 retrieval, citations)."""

import uuid
from datetime import UTC, datetime

from domain.entities.document import Document, DocumentSource, DocumentStatus
from domain.entities.extracted_table import ExtractedTable
from domain.entities.indexed_chunk import IndexedChunk
from domain.entities.metadata_filter import MetadataFilter
from domain.entities.parsed_document import DocumentMetadata, ParsedDocument, ParsedPage
from domain.entities.scored_chunk import ScoredChunk
from rag.chunking.table_chunk_builder import TABLE_CONTENT_TYPE, TableChunkBuilder
from rag.citations.citation_generator import CitationGenerator
from rag.embeddings.contextual_embedding import ContextualEmbedTextBuilder
from rag.retrieval.bm25_index import BM25Index
from rag.retrieval.tokenizer import tokenize
from services.knowledge_base.ingestion_pipeline import DocumentIngestionPipeline

_FILENAME = "Class_11_Political_Science_English_2024_Edition.pdf"


def _parsed_document() -> ParsedDocument:
    pages = [
        ParsedPage(
            number=1,
            text=(
                "UNIT 2 Constitution of India\n"
                "\n"
                "2.1 Fundamental Rights\n"
                "\n"
                "The constitution guarantees several fundamental rights to citizens."
            ),
            headings=[],
        ),
        ParsedPage(number=2, text="Further discussion of rights continues on this page.", headings=[]),
    ]
    return ParsedDocument(
        metadata=DocumentMetadata(filename=_FILENAME, file_type="pdf", total_pages=len(pages)),
        pages=pages,
    )


def _rights_table(page: int = 2) -> ExtractedTable:
    return ExtractedTable(
        header=("Article", "Fundamental Right"),
        rows=(("14", "Equality"), ("19", "Freedom"), ("21", "Right to Life")),
        page_start=page,
        page_end=page,
        extractor="docling",
    )


def test_table_chunk_inherits_all_section_metadata():
    chunks = TableChunkBuilder().build(_parsed_document(), [_rights_table()], start_index=5)

    assert len(chunks) == 1
    chunk = chunks[0]
    assert chunk.index == 5  # continues after the text chunks
    assert chunk.content_type == TABLE_CONTENT_TYPE
    assert chunk.unit == "UNIT 2 Constitution of India"
    assert chunk.section == "2.1 Fundamental Rights"
    assert chunk.subject == "political science"  # filename-derived, like text chunks
    assert chunk.page_start == 2 and chunk.page_end == 2
    assert chunk.text.startswith("| Article | Fundamental Right |")  # markdown
    assert "Article 14 – Equality" in chunk.embed_text  # plain text


def test_table_before_any_section_still_gets_book_subject():
    table = _rights_table(page=1)
    parsed = ParsedDocument(
        metadata=DocumentMetadata(filename=_FILENAME, file_type="pdf", total_pages=1),
        pages=[ParsedPage(number=1, text="Front matter with no headings at all.", headings=[])],
    )

    chunks = TableChunkBuilder().build(parsed, [table], start_index=0)

    assert chunks[0].unit is None
    assert chunks[0].subject == "political science"
    assert chunks[0].content_type == TABLE_CONTENT_TYPE


def test_vector_metadata_for_table_chunk_keeps_every_field():
    """The metadata requirement: nothing is lost on the way into Chroma."""
    chunk = TableChunkBuilder().build(_parsed_document(), [_rights_table()], start_index=0)[0]
    now = datetime.now(UTC)
    document = Document(
        id=uuid.uuid4(), title="t", filename=_FILENAME, file_type="pdf", source=DocumentSource.UPLOAD,
        language="en", uploaded_at=now, updated_at=now, status=DocumentStatus.PROCESSING, hash="h", total_pages=2,
    )

    metadata = DocumentIngestionPipeline._build_vector_metadata(document, chunk)

    assert metadata["content_type"] == "table"
    assert metadata["subject"] == "political science"
    assert metadata["unit"] == "UNIT 2 Constitution of India"
    assert metadata["section"] == "2.1 Fundamental Rights"
    assert metadata["page_start"] == 2 and metadata["page_end"] == 2
    assert metadata["document_id"] == str(document.id)


def test_contextual_embed_header_wraps_plain_text_not_markdown():
    chunk = TableChunkBuilder().build(_parsed_document(), [_rights_table()], start_index=0)[0]
    now = datetime.now(UTC)
    document = Document(
        id=uuid.uuid4(), title="Class_11_Political_Science", filename=_FILENAME, file_type="pdf",
        source=DocumentSource.UPLOAD, language="en", uploaded_at=now, updated_at=now,
        status=DocumentStatus.PROCESSING, hash="h", total_pages=2,
    )

    [with_embed_text] = ContextualEmbedTextBuilder().apply(document, [chunk])

    assert "Article 14 – Equality" in with_embed_text.embed_text  # plain-text body
    assert "|---|" not in with_embed_text.embed_text  # not the markdown grid
    assert "UNIT 2 Constitution of India" in with_embed_text.embed_text  # usual contextual header
    assert with_embed_text.text == chunk.text  # stored text stays markdown


def test_table_chunk_is_retrievable_by_cell_words_via_bm25():
    """Retrieval parity: the stored markdown tokenizes to plain cell words,
    so lexical search finds the table like any paragraph chunk - and the
    content_type filter can target it."""
    chunk = TableChunkBuilder().build(_parsed_document(), [_rights_table()], start_index=0)[0]
    # Three documents: with only two, a term present in exactly half the
    # corpus gets IDF ln(1) = 0 and BM25 scores nothing - a tiny-corpus
    # artifact, not a retrieval property.
    corpus = [
        IndexedChunk(id="table-1", text=chunk.text, metadata={"content_type": "table"}),
        IndexedChunk(id="prose-1", text="Unrelated prose about panchayat elections.", metadata={"content_type": "concept"}),
        IndexedChunk(id="prose-2", text="More prose about federal structures and councils.", metadata={"content_type": "concept"}),
    ]
    index = BM25Index(corpus=corpus)

    results = index.search(tokenize("article 21 right to life"), top_k=2)

    assert results and results[0].chunk_id == "table-1"

    filtered = index.search(
        tokenize("article 21"), top_k=2, metadata_filter=MetadataFilter(is_in={"content_type": ("concept", "table")})
    )
    assert [r.chunk_id for r in filtered] == ["table-1"]


def test_citation_from_table_chunk_shows_unit_section_and_page():
    """Citation preservation: an answer sourced from a table cites the same
    book/unit/section/pages a paragraph chunk would."""
    chunk = TableChunkBuilder().build(_parsed_document(), [_rights_table()], start_index=0)[0]
    now = datetime.now(UTC)
    document = Document(
        id=uuid.uuid4(), title="t", filename=_FILENAME, file_type="pdf", source=DocumentSource.UPLOAD,
        language="en", uploaded_at=now, updated_at=now, status=DocumentStatus.PROCESSING, hash="h", total_pages=2,
    )
    metadata = DocumentIngestionPipeline._build_vector_metadata(document, chunk)

    citation = CitationGenerator().generate(
        [ScoredChunk(chunk_id="table-1", text=chunk.text, metadata=metadata, score=1.0)],
        document_names={str(document.id): "Class 11 Political Science"},
    )[0]

    assert citation.document_name == "Class 11 Political Science"
    assert citation.unit == "Unit 2"
    assert citation.section == "Section 2.1"
    assert "2" in citation.page
