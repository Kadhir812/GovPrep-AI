"""Camelot-backed table extraction - the fallback for digital PDFs when
Docling produced nothing usable.

Tries `lattice` flavor first (bordered tables via ruled lines; needs
Ghostscript) and falls back to `stream` flavor (borderless tables via text
alignment; pure Python) when lattice is unavailable or finds nothing.
Camelot only reads from a file path, so the bytes are written to a temp file
for the duration of the call. Guarded import: an environment without
`camelot` degrades via TableExtractionError instead of breaking ingestion."""

import os
import tempfile

from core.exceptions.table_extraction import TableExtractionError
from domain.entities.extracted_table import ExtractedTable
from domain.interfaces.table_extractor import ITableExtractor

_EXTRACTOR_NAME = "camelot"
_FLAVORS = ("lattice", "stream")


class CamelotTableExtractor(ITableExtractor):
    @property
    def name(self) -> str:
        return _EXTRACTOR_NAME

    def extract(self, content: bytes, pages: set[int]) -> list[ExtractedTable]:
        if not pages:
            return []
        try:
            import camelot
        except ImportError as exc:
            raise TableExtractionError("camelot is not installed") from exc

        pages_argument = ",".join(str(page) for page in sorted(pages))
        temp_file = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False)
        try:
            temp_file.write(content)
            temp_file.close()
            return self._extract_from_path(camelot, temp_file.name, pages_argument)
        finally:
            try:
                os.unlink(temp_file.name)
            except OSError:
                # Windows: camelot's PDF handler can still hold the file open
                # here; a leaked temp file must not mask the extraction result
                # (observed as PermissionError swallowing real results).
                pass

    def _extract_from_path(self, camelot, path: str, pages_argument: str) -> list[ExtractedTable]:
        last_error: Exception | None = None
        for flavor in _FLAVORS:
            try:
                table_list = camelot.read_pdf(path, pages=pages_argument, flavor=flavor)
            except Exception as exc:  # lattice raises when Ghostscript is missing
                last_error = exc
                continue
            extracted = [table for table in map(self._to_extracted_table, table_list) if table is not None]
            if extracted:
                return extracted
        if last_error is not None:
            raise TableExtractionError(f"camelot failed: {last_error}") from last_error
        return []

    @staticmethod
    def _to_extracted_table(camelot_table) -> ExtractedTable | None:
        data_frame = camelot_table.df
        if data_frame.empty or len(data_frame) < 2:
            return None
        # Camelot's DataFrame has no header - its first row is the table's
        # header row.
        values = [[str(cell) if cell is not None else "" for cell in row] for row in data_frame.values]
        page = int(getattr(camelot_table, "page", 1))
        return ExtractedTable(
            header=tuple(values[0]),
            rows=tuple(tuple(row) for row in values[1:]),
            page_start=page,
            page_end=page,
            extractor=_EXTRACTOR_NAME,
        )
