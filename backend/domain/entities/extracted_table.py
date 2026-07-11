from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ExtractedTable:
    """One table lifted out of a document by a table extractor, in a
    representation-neutral form: a header row plus data rows of cell text.
    Rendering into markdown (structured, for prompts/storage) and plain text
    (lexical, for embeddings) happens in rag/parsing/tables/table_renderer.py
    so both representations always originate from this same extraction -
    never from two separate passes over the PDF.

    `page_start`/`page_end` are 1-based document page numbers; a multi-page
    table spans them. `extractor` names which backend produced it ("docling",
    "camelot") - diagnostic only, never used for logic."""

    header: tuple[str, ...]
    rows: tuple[tuple[str, ...], ...]
    page_start: int
    page_end: int
    extractor: str

    @property
    def row_count(self) -> int:
        return len(self.rows)

    @property
    def column_count(self) -> int:
        return len(self.header)
