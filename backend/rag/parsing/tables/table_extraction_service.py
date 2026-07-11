"""Chain-of-responsibility over table extractors, gated by cheap detection.

Flow per document: TablePageDetector flags candidate pages (geometric, no
models) -> the primary extractor (Docling) runs on exactly those pages ->
any flagged pages it produced no *usable* table for go to the next extractor
(Camelot) -> pages still uncovered simply continue through the existing text
pipeline unchanged. One extractor pass per page in the common case; the
fallback only ever sees the primary's leftovers - never the whole document.

Failure posture: this service never raises. A crashing detector or extractor
(missing library, unreadable PDF, backend bug) is logged and treated as
"found nothing" - table extraction failures must never fail document
ingestion."""

import logging
from collections.abc import Sequence

from core.exceptions.table_extraction import TableExtractionError
from domain.entities.extracted_table import ExtractedTable
from domain.interfaces.table_extractor import ITableExtractor
from rag.parsing.tables.table_detector import TablePageDetector

_logger = logging.getLogger(__name__)

_MIN_USABLE_COLUMNS = 2
_MIN_USABLE_ROWS = 1
_MIN_FILLED_CELL_FRACTION = 0.5


def _is_usable(table: ExtractedTable) -> bool:
    """Malformed-extraction guard: a usable table has real two-dimensional
    shape and mostly non-empty cells. Single-column or near-empty grids are
    extraction noise (decorative boxes, mis-detected prose) - dropped here so
    they never become chunks."""
    if table.column_count < _MIN_USABLE_COLUMNS or table.row_count < _MIN_USABLE_ROWS:
        return False
    cells = [cell for row in table.rows for cell in row]
    if not cells:
        return False
    filled = sum(1 for cell in cells if cell and cell.strip())
    return filled / len(cells) >= _MIN_FILLED_CELL_FRACTION


class TableExtractionService:
    def __init__(self, detector: TablePageDetector, extractors: Sequence[ITableExtractor]) -> None:
        self._detector = detector
        self._extractors = list(extractors)

    def extract(self, content: bytes) -> list[ExtractedTable]:
        try:
            candidate_pages = self._detector.detect(content)
        except Exception:
            _logger.exception("table page detection failed; skipping table extraction")
            return []
        if not candidate_pages:
            return []

        extracted: list[ExtractedTable] = []
        remaining_pages = set(candidate_pages)
        for extractor in self._extractors:
            if not remaining_pages:
                break
            try:
                tables = extractor.extract(content, remaining_pages)
            except TableExtractionError as error:
                _logger.warning("table extractor %r unavailable/failed: %s", extractor.name, error)
                continue
            except Exception:
                _logger.exception("table extractor %r crashed; trying next", extractor.name)
                continue
            usable = [table for table in tables if _is_usable(table)]
            extracted.extend(usable)
            for table in usable:
                remaining_pages -= set(range(table.page_start, table.page_end + 1))
        return extracted
