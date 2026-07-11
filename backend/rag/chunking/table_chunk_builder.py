"""Build dedicated table chunks from extracted tables.

Each table becomes exactly one Chunk with content_type="table" - never merged
into surrounding paragraph chunks (the existing text chunks are untouched;
table chunks are additive). All structural metadata (subject, unit, section,
heading, heading path) is inherited from the section the table appears in,
resolved by page: the last section in reading order whose page range covers
the table's first page. That keeps every existing metadata field - and
therefore metadata filtering, citations, and the contextual embedding header
- working for table chunks with zero changes to those stages.

chunk.text is the markdown rendering (structure preserved for prompts;
BM25's tokenizer strips markdown syntax, so the same string serves lexical
retrieval). chunk.embed_text is the plain-text rendering - the contextual
embed-text builder wraps *that* in the usual title/unit/section header
instead of the markdown (see contextual_embedding.py)."""

from domain.entities.chunk import Chunk
from domain.entities.extracted_table import ExtractedTable
from domain.entities.parsed_document import ParsedDocument
from domain.entities.structured_document import DocumentSection
from domain.interfaces.document_structurer import IDocumentStructurer
from rag.chunking.token_estimator import estimate_tokens
from rag.parsing.tables.table_renderer import render_markdown, render_plain_text
from rag.structuring.document_structurer import DocumentStructurer

TABLE_CONTENT_TYPE = "table"


class TableChunkBuilder:
    def __init__(self, structurer: IDocumentStructurer | None = None) -> None:
        self._structurer = structurer or DocumentStructurer()

    def build(self, document: ParsedDocument, tables: list[ExtractedTable], start_index: int) -> list[Chunk]:
        if not tables:
            return []
        sections = self._structurer.structure(document).sections
        ordered_tables = sorted(tables, key=lambda table: (table.page_start, table.page_end))

        chunks: list[Chunk] = []
        for offset, table in enumerate(ordered_tables):
            section = _enclosing_section(sections, table.page_start)
            heading_path = section.heading_path if section else ()
            markdown = render_markdown(table)
            chunks.append(
                Chunk(
                    index=start_index + offset,
                    text=markdown,
                    embed_text=render_plain_text(table),
                    unit=heading_path[0].title if len(heading_path) >= 1 else None,
                    section=heading_path[1].title if len(heading_path) >= 2 else None,
                    heading=heading_path[-1].title if heading_path else None,
                    heading_path=tuple(heading.title for heading in heading_path),
                    content_type=TABLE_CONTENT_TYPE,
                    page_start=table.page_start,
                    page_end=max(table.page_start, table.page_end),
                    token_count=estimate_tokens(markdown),
                    subject=section.subject if section else _document_subject(sections),
                )
            )
        return chunks


def _enclosing_section(sections: list[DocumentSection], page: int) -> DocumentSection | None:
    """The last section in reading order whose page range covers `page` -
    sections share pages, and the later section is the one actually open at
    the table's position more often than not. Falls back to the last section
    that *starts* at or before the page (covers tables on a section's
    trailing page when page ranges are conservative), else None."""
    covering = [section for section in sections if section.page_start <= page <= section.page_end]
    if covering:
        return covering[-1]
    preceding = [section for section in sections if section.page_start <= page]
    return preceding[-1] if preceding else None


def _document_subject(sections: list[DocumentSection]) -> str:
    """Book-level subject for a table no section claims (e.g. a table before
    the first heading): every section of a document shares the same
    filename-derived default, so the first section's subject is the book's."""
    return sections[0].subject if sections else ""
