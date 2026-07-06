from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class DocumentMetadata:
    filename: str
    file_type: str
    total_pages: int


@dataclass(frozen=True, slots=True)
class ParsedPage:
    number: int
    text: str
    headings: list[str]


@dataclass(frozen=True, slots=True)
class ParsedDocument:
    metadata: DocumentMetadata
    pages: list[ParsedPage]
