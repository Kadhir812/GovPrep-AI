"""The extractor chain's gating, fallback, and never-fail guarantees - all
with fake detectors/extractors, so no docling/camelot installation is needed
to run these."""

from core.exceptions.table_extraction import TableExtractionError
from domain.entities.extracted_table import ExtractedTable
from domain.interfaces.table_extractor import ITableExtractor
from rag.parsing.tables.table_extraction_service import TableExtractionService

_PDF_BYTES = b"%PDF-fake"


def _table(page: int, page_end: int | None = None, extractor: str = "fake") -> ExtractedTable:
    return ExtractedTable(
        header=("Article", "Right"),
        rows=(("14", "Equality"), ("19", "Freedom")),
        page_start=page,
        page_end=page_end if page_end is not None else page,
        extractor=extractor,
    )


class _FakeDetector:
    def __init__(self, pages: set[int], crash: bool = False) -> None:
        self._pages = pages
        self._crash = crash
        self.calls = 0

    def detect(self, content: bytes) -> set[int]:
        self.calls += 1
        if self._crash:
            raise RuntimeError("detector exploded")
        return set(self._pages)


class _FakeExtractor(ITableExtractor):
    def __init__(self, name: str, tables: list[ExtractedTable] | None = None, error: Exception | None = None) -> None:
        self._name = name
        self._tables = tables or []
        self._error = error
        self.received_pages: list[set[int]] = []

    @property
    def name(self) -> str:
        return self._name

    def extract(self, content: bytes, pages: set[int]) -> list[ExtractedTable]:
        self.received_pages.append(set(pages))
        if self._error is not None:
            raise self._error
        return list(self._tables)


def test_no_detected_pages_means_no_extractor_ever_runs():
    """The performance requirement: extraction only runs when a page appears
    to contain a table."""
    primary = _FakeExtractor("primary", tables=[_table(1)])
    service = TableExtractionService(detector=_FakeDetector(set()), extractors=[primary])

    assert service.extract(_PDF_BYTES) == []
    assert primary.received_pages == []


def test_primary_success_skips_the_fallback_entirely():
    primary = _FakeExtractor("primary", tables=[_table(3)])
    fallback = _FakeExtractor("fallback", tables=[_table(3, extractor="fallback")])
    service = TableExtractionService(detector=_FakeDetector({3}), extractors=[primary, fallback])

    result = service.extract(_PDF_BYTES)

    assert [table.extractor for table in result] == ["fake"]
    assert fallback.received_pages == []  # never called - one extractor per page


def test_unavailable_primary_falls_back_to_camelot_position():
    primary = _FakeExtractor("primary", error=TableExtractionError("docling is not installed"))
    fallback = _FakeExtractor("fallback", tables=[_table(3, extractor="camelot")])
    service = TableExtractionService(detector=_FakeDetector({3}), extractors=[primary, fallback])

    result = service.extract(_PDF_BYTES)

    assert [table.extractor for table in result] == ["camelot"]
    assert fallback.received_pages == [{3}]


def test_crashing_extractor_is_survived_not_propagated():
    primary = _FakeExtractor("primary", error=RuntimeError("backend bug"))
    fallback = _FakeExtractor("fallback", tables=[_table(3)])
    service = TableExtractionService(detector=_FakeDetector({3}), extractors=[primary, fallback])

    assert len(service.extract(_PDF_BYTES)) == 1


def test_fallback_only_sees_pages_the_primary_did_not_cover():
    primary = _FakeExtractor("primary", tables=[_table(3)])
    fallback = _FakeExtractor("fallback", tables=[_table(7, extractor="camelot")])
    service = TableExtractionService(detector=_FakeDetector({3, 7}), extractors=[primary, fallback])

    result = service.extract(_PDF_BYTES)

    assert fallback.received_pages == [{7}]  # page 3 already covered by primary
    assert {table.page_start for table in result} == {3, 7}


def test_multi_page_table_covers_its_whole_page_range():
    primary = _FakeExtractor("primary", tables=[_table(3, page_end=5)])
    fallback = _FakeExtractor("fallback", tables=[])
    service = TableExtractionService(detector=_FakeDetector({3, 4, 5}), extractors=[primary, fallback])

    service.extract(_PDF_BYTES)

    assert fallback.received_pages == []  # 3-5 all covered by the one table


def test_all_extractors_failing_never_fails_extraction():
    """The failure-handling requirement: continue using the existing parser
    (i.e. zero table chunks) without raising."""
    service = TableExtractionService(
        detector=_FakeDetector({3}),
        extractors=[
            _FakeExtractor("primary", error=TableExtractionError("unavailable")),
            _FakeExtractor("fallback", error=RuntimeError("crashed")),
        ],
    )

    assert service.extract(_PDF_BYTES) == []


def test_crashing_detector_never_fails_extraction():
    primary = _FakeExtractor("primary", tables=[_table(1)])
    service = TableExtractionService(detector=_FakeDetector(set(), crash=True), extractors=[primary])

    assert service.extract(_PDF_BYTES) == []
    assert primary.received_pages == []


def test_malformed_tables_are_dropped_and_their_pages_retried():
    single_column = ExtractedTable(header=("Only",), rows=(("one",),), page_start=3, page_end=3, extractor="primary")
    mostly_empty = ExtractedTable(
        header=("A", "B"), rows=(("", ""), ("", ""), ("x", "")), page_start=4, page_end=4, extractor="primary"
    )
    primary = _FakeExtractor("primary", tables=[single_column, mostly_empty])
    fallback = _FakeExtractor("fallback", tables=[_table(3, extractor="camelot")])
    service = TableExtractionService(detector=_FakeDetector({3, 4}), extractors=[primary, fallback])

    result = service.extract(_PDF_BYTES)

    # Neither malformed extraction became a table; the fallback got both pages.
    assert fallback.received_pages == [{3, 4}]
    assert [table.extractor for table in result] == ["camelot"]
