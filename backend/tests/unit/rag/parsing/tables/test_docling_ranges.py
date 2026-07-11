"""_contiguous_ranges: page-set -> bounded conversion windows. The cap
exists because an uncapped contiguous run on a 900+ page book grew Docling's
memory until the process died with std::bad_alloc (observed live on Indian
Polity, page-59 preprocess failure escalating to a dead worker)."""

from rag.parsing.tables.docling_extractor import _MAX_PAGES_PER_CONVERSION, _contiguous_ranges


def test_collapses_contiguous_pages_into_one_range():
    assert list(_contiguous_ranges({2, 3, 4, 9})) == [(2, 4), (9, 9)]


def test_single_page():
    assert list(_contiguous_ranges({7})) == [(7, 7)]


def test_long_run_is_split_into_bounded_windows():
    pages = set(range(1, 42))  # 41 contiguous pages, cap is 16

    windows = list(_contiguous_ranges(pages))

    assert windows == [(1, 16), (17, 32), (33, 41)]
    assert all(end - start + 1 <= _MAX_PAGES_PER_CONVERSION for start, end in windows)


def test_windows_cover_exactly_the_input_pages():
    pages = {1, 2, 3, 5, 6} | set(range(20, 60))

    covered: set[int] = set()
    for start, end in _contiguous_ranges(pages):
        assert end - start + 1 <= _MAX_PAGES_PER_CONVERSION
        window = set(range(start, end + 1))
        assert not (window & covered), "windows must not overlap"
        covered |= window

    assert covered == pages  # nothing lost, nothing invented (gaps preserved)


def test_run_exactly_at_the_cap_stays_one_window():
    pages = set(range(1, _MAX_PAGES_PER_CONVERSION + 1))

    assert list(_contiguous_ranges(pages)) == [(1, _MAX_PAGES_PER_CONVERSION)]
