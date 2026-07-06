import re
from collections import Counter

_INDD_FOOTER_PATTERN = re.compile(
    r".*\.indd\s+\d+\s+\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}\s+\d{1,2}[:.]\d{2}(?:[:.]\d{2})?.*",
    re.IGNORECASE,
)
_URL_LINE_PATTERN = re.compile(r"^\s*www\.\S+\s*$", re.IGNORECASE)
_ROMAN_NUMERAL_PATTERN = r"M{0,4}(?:CM|CD|D?C{0,3})(?:XC|XL|L?X{0,3})(?:IX|IV|V?I{0,3})"
_PAGE_NUMBER_LINE_PATTERN = re.compile(rf"^\s*(?:{_ROMAN_NUMERAL_PATTERN}|\d{{1,4}})\s*$", re.IGNORECASE)
# Requires at least one digit so genuine short all-caps words (headings like
# "GLOSSARY", acronyms) are never mistaken for a QR-code caption label.
_QR_LABEL_PATTERN = re.compile(r"^(?=[A-Z0-9]{4,8}$)[A-Z]*\d[A-Z0-9]*$")
_TIMESTAMP_LINE_PATTERN = re.compile(r"^\s*\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}\s+\d{1,2}[:.]\d{2}(?:[:.]\d{2})?\s*$")

_ARTIFACT_LINE_PATTERNS = (
    _INDD_FOOTER_PATTERN,
    _URL_LINE_PATTERN,
    _PAGE_NUMBER_LINE_PATTERN,
    _QR_LABEL_PATTERN,
    _TIMESTAMP_LINE_PATTERN,
)

_HYPHEN_LINEBREAK_PATTERN = re.compile(r"(\w)-\n(\w)")
_MULTI_BLANK_LINE_PATTERN = re.compile(r"\n{3,}")
_TRAILING_INLINE_SPACE_PATTERN = re.compile(r"[ \t]+\n")
_REPEATED_INLINE_SPACE_PATTERN = re.compile(r"[ \t]{2,}")


def _is_artifact_line(line: str) -> bool:
    stripped = line.strip()
    if not stripped:
        return False
    return any(pattern.match(stripped) for pattern in _ARTIFACT_LINE_PATTERNS)


def strip_known_artifacts(text: str) -> str:
    """Drop lines matching known textbook print artifacts: InDesign export
    footers (`*.indd <n> <date> <time>`), tntextbooks.in URLs, standalone page
    numbers/roman numerals, QR-code caption labels, bare timestamps."""
    return "\n".join(line for line in text.splitlines() if not _is_artifact_line(line))


def dehyphenate(text: str) -> str:
    return _HYPHEN_LINEBREAK_PATTERN.sub(r"\1\2", text)


def normalize_whitespace(text: str) -> str:
    text = _TRAILING_INLINE_SPACE_PATTERN.sub("\n", text)
    text = _REPEATED_INLINE_SPACE_PATTERN.sub(" ", text)
    text = _MULTI_BLANK_LINE_PATTERN.sub("\n\n", text)
    return text.strip()


def clean_page_text(text: str) -> str:
    """Single-page cleaning pipeline: strip known artifacts, de-hyphenate,
    normalize whitespace. Used for single-page documents (TXT/Markdown) where
    cross-page repeated-line detection does not apply."""
    if not text:
        return text
    return normalize_whitespace(dehyphenate(strip_known_artifacts(text)))


def remove_repeated_lines(pages: list[str], min_page_fraction: float = 0.35) -> list[str]:
    """Drop lines that repeat verbatim across a large fraction of pages — running
    headers/footers, publisher boilerplate, recurring chapter banners. Frequency
    based rather than content based, so it works for any textbook, not just one
    subject."""
    if len(pages) < 3:
        return pages

    line_page_counts: Counter[str] = Counter()
    for page_text in pages:
        line_page_counts.update({line.strip() for line in page_text.splitlines() if line.strip()})

    threshold = max(2, round(len(pages) * min_page_fraction))
    repeated = {line for line, count in line_page_counts.items() if count >= threshold}

    return [
        "\n".join(line for line in page_text.splitlines() if line.strip() not in repeated) for page_text in pages
    ]


def clean_document_pages(pages: list[str]) -> list[str]:
    """Multi-page cleaning pipeline: strip known per-line artifacts, remove
    lines repeated across many pages, then de-hyphenate and normalize each page."""
    stripped = [strip_known_artifacts(page) for page in pages]
    deduped = remove_repeated_lines(stripped)
    return [normalize_whitespace(dehyphenate(page)) for page in deduped]
