from dataclasses import dataclass, replace

from domain.entities.chunk import Chunk
from domain.entities.document import Document
from domain.interfaces.embed_text_builder import IEmbedTextBuilder

_HEADER_SEPARATOR = "-" * 50


@dataclass(frozen=True, slots=True)
class BookMetadata:
    """Book-level identity shared by every chunk of one textbook. Pointing this
    module at a different Samacheer Kalvi book only requires a new instance of
    this class — no parsing/chunking logic is tied to any board, grade, or subject."""

    board: str
    grade: str
    subject: str
    medium: str
    edition: str | None = None


def normalize_metadata_value(value: str) -> str:
    """Lowercase, whitespace-collapsed, underscore-joined form suitable for
    equality filtering in a metadata store, e.g. "Political Science" -> "political_science"."""
    return "_".join(value.strip().lower().split())


def _format_page_range(page_start: int, page_end: int) -> str:
    return f"Page {page_start}" if page_start == page_end else f"Pages {page_start}-{page_end}"


def _labeled(label: str, value: str) -> str:
    """Prefix `value` with `label` unless value already starts with that word —
    heading text is captured verbatim (e.g. "UNIT 1 ...", "1.1 Meaning ..."), so a
    blind prefix would otherwise duplicate the label ("Unit UNIT 1 ...")."""
    if value.strip().lower().startswith(label.lower()):
        return value
    return f"{label} {value}"


def build_embed_text(chunk: Chunk, book: BookMetadata) -> str:
    """Prepend a contextual header (book/unit/section/heading/page identity) to
    a chunk's text for embedding purposes only — chunk.text itself is untouched."""
    header_lines = [book.board, f"Class {book.grade}", book.subject, f"{book.medium} Medium"]
    if book.edition:
        header_lines.append(book.edition)
    if chunk.unit:
        header_lines.append(_labeled("Unit", chunk.unit))
    if chunk.section:
        header_lines.append(_labeled("Section", chunk.section))
    if chunk.heading and chunk.heading not in (chunk.unit, chunk.section):
        header_lines.append(chunk.heading)
    header_lines.append(_format_page_range(chunk.page_start, chunk.page_end))

    return "\n".join(header_lines) + f"\n{_HEADER_SEPARATOR}\n" + chunk.text


def build_chunk_metadata(chunk: Chunk, book: BookMetadata) -> dict[str, str | int]:
    """Flat, filter-ready metadata combining book identity with structural chunk
    metadata; string values are normalized for equality filtering."""
    metadata: dict[str, str | int] = {
        "board": normalize_metadata_value(book.board),
        "class": normalize_metadata_value(book.grade),
        "subject": normalize_metadata_value(book.subject),
        "medium": normalize_metadata_value(book.medium),
        "unit": normalize_metadata_value(chunk.unit) if chunk.unit else "",
        "section": normalize_metadata_value(chunk.section) if chunk.section else "",
        "heading": chunk.heading or "",
        "content_type": chunk.content_type,
        "page_start": chunk.page_start,
        "page_end": chunk.page_end,
        "token_count": chunk.token_count,
    }
    if book.edition:
        metadata["edition"] = normalize_metadata_value(book.edition)
    return metadata


def apply_contextual_embedding(chunks: list[Chunk], book: BookMetadata) -> list[Chunk]:
    """Return new Chunk instances with embed_text populated from the contextual
    header. chunk.text (the original textbook content) is never modified."""
    return [replace(chunk, embed_text=build_embed_text(chunk, book)) for chunk in chunks]


class ContextualEmbedTextBuilder(IEmbedTextBuilder):
    """Document-level variant of build_embed_text for the live ingestion
    pipeline: the header is derived from the Document entity itself (title +
    unit/section/heading path + page range) rather than a hand-supplied
    BookMetadata, so it works for any uploaded document, not just one textbook.
    Only embed_text changes — chunk.text stays the original content."""

    def apply(self, document: Document, chunks: list[Chunk]) -> list[Chunk]:
        # Titles come from the uploaded filename's stem, so turn separator
        # underscores into spaces for the embedding model's benefit.
        title = " ".join(document.title.replace("_", " ").split())
        return [replace(chunk, embed_text=self._build(title, chunk)) for chunk in chunks]

    @staticmethod
    def _build(title: str, chunk: Chunk) -> str:
        header_lines = [title]
        if chunk.unit:
            header_lines.append(_labeled("Unit", chunk.unit))
        if chunk.section:
            header_lines.append(_labeled("Section", chunk.section))
        if chunk.heading and chunk.heading not in (chunk.unit, chunk.section):
            header_lines.append(chunk.heading)
        header_lines.append(_format_page_range(chunk.page_start, chunk.page_end))
        # Table chunks arrive with their plain-text rendering pre-set as
        # embed_text (see rag/chunking/table_chunk_builder.py) - that reads
        # better to an embedding model than chunk.text's markdown grid, so
        # it becomes the body; the header wrap is identical either way.
        body = chunk.embed_text if chunk.content_type == "table" and chunk.embed_text != chunk.text else chunk.text
        return "\n".join(header_lines) + f"\n{_HEADER_SEPARATOR}\n" + body
