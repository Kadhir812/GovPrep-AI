from dataclasses import dataclass

from domain.entities.parsed_document import DocumentMetadata


@dataclass(frozen=True, slots=True)
class Heading:
    title: str
    level: int
    page: int
    start_offset: int
    end_offset: int


@dataclass(frozen=True, slots=True)
class DocumentSection:
    """A semantic slice of a document bounded by headings — may span several
    physical pages, and never includes the heading lines themselves (those are
    carried separately via heading_path so chunks built from `text` alone can
    never be heading-only)."""

    heading_path: tuple[Heading, ...]
    text: str
    content_type: str
    page_start: int
    page_end: int
    abs_start: int = 0
    """Character offset of `text[0]` within the document's combined text
    (all pages joined) - lets a chunker resolve the exact page(s) a specific
    slice of `text` came from, rather than only the section's own page range."""
    subject: str = ""
    """Academic subject this section belongs to ("history", "political
    science", ...). Assigned after section building by
    rag/structuring/subject_rules.py - book-level for single-subject books,
    divider-page-derived for multi-subject Social Science books (Classes
    6-10). Empty only on a DocumentSection that never went through
    DocumentStructurer.structure()."""


# (page_number, start_offset, end_offset) within the document's combined text.
PageBounds = tuple[int, int, int]


@dataclass(frozen=True, slots=True)
class StructuredDocument:
    metadata: DocumentMetadata
    sections: list[DocumentSection]
    page_bounds: tuple[PageBounds, ...] = ()
