"""Cheap per-page table detection gating the expensive extractors.

Uses PyMuPDF's built-in geometric table finder (already a dependency of the
parser - no new packages, no models, no LLM). Two passes per page:

- **lines strategy** (default): finds bordered tables from ruled lines -
  high precision, so any hit counts.
- **text strategy**: finds borderless tables from text alignment - noisy
  (two-column prose can look like a giant 2-column table), so a hit only
  counts under stricter shape limits (enough rows, a plausible column count,
  and mostly non-empty header cells).

False positives here only cost one wasted extractor call on that page; false
negatives lose a table entirely - so the thresholds lean permissive on the
precise pass and strict on the noisy one."""

import pymupdf

_MIN_ROWS = 2
_MIN_COLUMNS = 2
# A real textbook table rarely exceeds this many columns; text-strategy
# "tables" wider than this are almost always mis-detected prose layout.
_TEXT_STRATEGY_MAX_COLUMNS = 8
_TEXT_STRATEGY_MIN_ROWS = 3
_TEXT_STRATEGY_MIN_FILLED_HEADER_FRACTION = 0.5


class TablePageDetector:
    def detect(self, content: bytes) -> set[int]:
        """1-based page numbers that appear to contain at least one table."""
        pages_with_tables: set[int] = set()
        with pymupdf.open(stream=content, filetype="pdf") as document:
            for page_index, page in enumerate(document):
                page_number = page_index + 1
                if self._has_bordered_table(page):
                    pages_with_tables.add(page_number)
                elif self._has_borderless_table(page):
                    pages_with_tables.add(page_number)
        return pages_with_tables

    @staticmethod
    def _has_bordered_table(page: pymupdf.Page) -> bool:
        for table in page.find_tables().tables:
            if table.row_count >= _MIN_ROWS and table.col_count >= _MIN_COLUMNS:
                return True
        return False

    @staticmethod
    def _has_borderless_table(page: pymupdf.Page) -> bool:
        for table in page.find_tables(strategy="text").tables:
            if not (
                table.row_count >= _TEXT_STRATEGY_MIN_ROWS
                and _MIN_COLUMNS <= table.col_count <= _TEXT_STRATEGY_MAX_COLUMNS
            ):
                continue
            header_cells = table.header.names if table.header else []
            filled = sum(1 for cell in header_cells if cell and cell.strip())
            if header_cells and filled / len(header_cells) >= _TEXT_STRATEGY_MIN_FILLED_HEADER_FRACTION:
                return True
        return False
