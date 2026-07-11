"""Docling-backed table extraction - the primary backend.

Docling's layout models handle bordered *and* borderless tables, merged
cells, and nested headers (flattened into compound column names by its
DataFrame export), which is why it runs first. It is also the heaviest
backend, so it only ever sees the pages the cheap PyMuPDF detector flagged
(passed as contiguous ranges - Docling converts by page range, not page
set). OCR is explicitly disabled (see _load_docling) - every target book is
a born-digital PDF with a real text layer, so OCR would only add a slow,
redundant pass with nothing for it to find; table_structure detection (the
part that actually finds tables) stays on. The import is deferred and
guarded: an environment without `docling` installed degrades to the next
extractor via TableExtractionError instead of breaking ingestion."""

import io
import logging
from collections.abc import Iterator

from core.exceptions.table_extraction import TableExtractionError
from domain.entities.extracted_table import ExtractedTable
from domain.interfaces.table_extractor import ITableExtractor

_logger = logging.getLogger(__name__)

_EXTRACTOR_NAME = "docling"

# Hard cap on pages per DocumentConverter.convert() call. Docling holds every
# page bitmap + model intermediates of a conversion in memory at once; on a
# table-dense 900+ page book (Indian Polity) an uncapped contiguous run grew
# until the process died with C++ std::bad_alloc mid-ingestion. Sixteen pages
# keeps the footprint flat regardless of book size, at the cost of a few more
# converter invocations (model load is already amortized - the converter
# instance is reused).
_MAX_PAGES_PER_CONVERSION = 16


def _contiguous_ranges(pages: set[int]) -> Iterator[tuple[int, int]]:
    """Collapse {2,3,4, 9} into (2,4), (9,9) - one Docling conversion per run
    instead of one per page - then split any run longer than
    _MAX_PAGES_PER_CONVERSION into bounded windows."""
    ordered = sorted(pages)
    start = previous = ordered[0]
    runs: list[tuple[int, int]] = []
    for page in ordered[1:]:
        if page == previous + 1:
            previous = page
            continue
        runs.append((start, previous))
        start = previous = page
    runs.append((start, previous))

    for run_start, run_end in runs:
        window_start = run_start
        while window_start <= run_end:
            window_end = min(window_start + _MAX_PAGES_PER_CONVERSION - 1, run_end)
            yield (window_start, window_end)
            window_start = window_end + 1


class DoclingTableExtractor(ITableExtractor):
    def __init__(self) -> None:
        self._converter = None  # built lazily; model load is expensive

    @property
    def name(self) -> str:
        return _EXTRACTOR_NAME

    def extract(self, content: bytes, pages: set[int]) -> list[ExtractedTable]:
        if not pages:
            return []
        converter, document_stream_type = self._load_docling()

        # Per-window failure isolation: one window blowing up (a corrupt
        # page, a memory spike) loses only that window's tables - the pages
        # it covered stay "uncovered" and flow to the fallback extractor via
        # TableExtractionService's remaining-pages logic. Only a total
        # wipeout (every window failed) is reported as extractor failure.
        tables: list[ExtractedTable] = []
        windows = list(_contiguous_ranges(pages))
        failed_windows = 0
        last_error: Exception | None = None
        for range_start, range_end in windows:
            try:
                stream = document_stream_type(name="document.pdf", stream=io.BytesIO(content))
                result = converter.convert(stream, page_range=(range_start, range_end))
                tables.extend(self._to_extracted_tables(result.document))
            except Exception as exc:  # docling raises library-specific errors
                failed_windows += 1
                last_error = exc
                _logger.warning(
                    "docling failed on pages %d-%d (%s); those pages fall through to the next extractor",
                    range_start,
                    range_end,
                    exc,
                )
        if failed_windows == len(windows) and last_error is not None:
            raise TableExtractionError(f"docling failed on every page range: {last_error}") from last_error
        return tables

    def _load_docling(self):
        try:
            from docling.datamodel.base_models import InputFormat
            from docling.datamodel.pipeline_options import PdfPipelineOptions
            from docling.document_converter import DocumentConverter, PdfFormatOption
            from docling_core.types.io import DocumentStream
        except ImportError as exc:
            raise TableExtractionError("docling is not installed") from exc
        if self._converter is None:
            # OCR is for scanned/image PDFs. Every book in this project's
            # target set (Samacheer Kalvi, Laxmikanth) is a born-digital PDF
            # with a real text layer, so OCR only adds a slow, redundant
            # RapidOCR pass per candidate page with nothing for it to find -
            # table_structure (the part that actually extracts tables) stays
            # on. If a genuinely scanned book is ever ingested, its pages
            # simply won't be picked up by table_detector.py's text-based
            # detection in the first place, so this trade-off costs nothing
            # for the books this pipeline targets.
            pipeline_options = PdfPipelineOptions(do_ocr=False, do_table_structure=True)
            self._converter = DocumentConverter(
                format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=pipeline_options)}
            )
        return self._converter, DocumentStream

    @staticmethod
    def _to_extracted_tables(document) -> list[ExtractedTable]:
        extracted: list[ExtractedTable] = []
        for table_item in getattr(document, "tables", []):
            try:
                data_frame = table_item.export_to_dataframe(doc=document)
            except TypeError:  # older docling versions have no `doc` parameter
                data_frame = table_item.export_to_dataframe()
            if data_frame.empty:
                continue
            # MultiIndex columns are Docling's nested headers - flatten each
            # column's header levels into one compound name.
            header = tuple(
                " - ".join(str(level) for level in column if str(level).strip())
                if isinstance(column, tuple)
                else str(column)
                for column in data_frame.columns
            )
            rows = tuple(tuple(str(cell) if cell is not None else "" for cell in row) for row in data_frame.values)
            provenance_pages = [prov.page_no for prov in getattr(table_item, "prov", []) or []]
            page_start = min(provenance_pages) if provenance_pages else 1
            page_end = max(provenance_pages) if provenance_pages else page_start
            extracted.append(
                ExtractedTable(
                    header=header,
                    rows=rows,
                    page_start=page_start,
                    page_end=page_end,
                    extractor=_EXTRACTOR_NAME,
                )
            )
        return extracted
