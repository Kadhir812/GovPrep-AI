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


@dataclass(frozen=True, slots=True)
class StructuredDocument:
    metadata: DocumentMetadata
    sections: list[DocumentSection]
