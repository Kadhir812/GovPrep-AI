import re
from collections.abc import Callable
from dataclasses import dataclass

from rag.parsing.heading_utils import MAX_HEADING_LENGTH, TERMINAL_PUNCTUATION

HeadingMatcher = Callable[[str], str | None]

_NUMBERED_HEADING_MAX_LENGTH = 100
_TITLE_CONNECTORS = {
    "a",
    "an",
    "and",
    "as",
    "in",
    "is",
    "of",
    "on",
    "or",
    "the",
    "to",
}
_IGNORED_FALLBACK_HEADINGS = {
    "A B",
    "ACTIVITY",
    "CONTENTS",
    "CONVERSATION",
    "DEBATE",
    "ICT CORNER",
    "KEY TERMS",
    "PART-II",
    "UNIT",
    "W E",
}


@dataclass(frozen=True, slots=True)
class HeadingRule:
    """One entry in a heading-detection strategy: a name (for debugging/config
    overrides), the hierarchy level it represents (1 = highest, e.g. Unit), and a
    matcher that returns the heading title for a line or None."""

    name: str
    level: int
    matcher: HeadingMatcher


def _regex_matcher(pattern: re.Pattern[str], max_length: int = _NUMBERED_HEADING_MAX_LENGTH) -> HeadingMatcher:
    def match(line: str) -> str | None:
        stripped = line.strip()
        if not stripped or len(stripped) > max_length or stripped.endswith(TERMINAL_PUNCTUATION):
            return None
        return stripped if pattern.match(stripped) else None

    return match


def _numbered_heading_matcher(pattern: re.Pattern[str], max_length: int = _NUMBERED_HEADING_MAX_LENGTH) -> HeadingMatcher:
    def match(line: str) -> str | None:
        stripped = line.strip()
        if not stripped or len(stripped) > max_length or stripped.endswith(TERMINAL_PUNCTUATION):
            return None
        match_result = pattern.match(stripped)
        if not match_result:
            return None
        number = match_result.group("number").rstrip(".")
        title = _trim_numbered_heading_tail(match_result.group("title"))
        return f"{number} {title}" if title else None

    return match


def _trim_numbered_heading_tail(title: str) -> str:
    """Trim body text accidentally merged onto a numbered heading line.

    PyMuPDF can flatten two-column textbook text so a line starts with a real
    heading and then continues with the first body sentence. For numbered
    headings, keep the title-like prefix and drop the prose-like tail.
    """
    words = title.split()
    kept: list[str] = []
    for word in words:
        core = word.strip("()[]{}:;,.!?\"'“”‘’")
        if not core:
            continue
        lower_core = core.lower()
        is_title_word = core[:1].isupper() or core.isupper() or any(char.isdigit() for char in core)
        if kept and lower_core not in _TITLE_CONNECTORS and not is_title_word:
            break
        kept.append(word)

    while kept and kept[-1].strip("()[]{}:;,.!?\"'“”‘’").lower() in _TITLE_CONNECTORS:
        kept.pop()

    return " ".join(kept).strip()


def _all_caps_matcher(line: str) -> str | None:
    stripped = line.strip()
    if not stripped or len(stripped) > MAX_HEADING_LENGTH or stripped.endswith(TERMINAL_PUNCTUATION):
        return None
    if _is_ignored_fallback_heading(stripped):
        return None
    return stripped if stripped.isupper() else None


def _title_case_matcher(line: str) -> str | None:
    stripped = line.strip()
    if not stripped or len(stripped) > MAX_HEADING_LENGTH or stripped.endswith(TERMINAL_PUNCTUATION):
        return None
    if _is_ignored_fallback_heading(stripped):
        return None
    return stripped if stripped.istitle() and not stripped.isupper() else None


def _is_ignored_fallback_heading(value: str) -> bool:
    normalized = " ".join(value.upper().split())
    return normalized in _IGNORED_FALLBACK_HEADINGS or normalized.startswith("ACTIVITY ")


_UNIT_PATTERN = re.compile(r"^UNIT\s+\d+\b", re.IGNORECASE)
_SUBSECTION_NUMBER_PATTERN = re.compile(r"^(?P<number>\d{1,2}\.\d{1,2}\.\d{1,2})\.?\s+(?P<title>\S.*)$")
_SECTION_NUMBER_PATTERN = re.compile(r"^(?P<number>\d{1,2}\.\d{1,2})\.?\s+(?P<title>\S.*)$")

# Default strategy: numbered patterns first (most specific / least ambiguous),
# falling back to the generic ALL-CAPS / Title-Case heuristics already used for
# plain-text heading detection. Every Samacheer Kalvi textbook follows the same
# "UNIT n" / "n.n Heading" / "n.n.n Heading" numbering convention regardless of
# subject, so none of this is Political-Science-specific.
DEFAULT_HEADING_RULES: list[HeadingRule] = [
    HeadingRule(name="unit", level=1, matcher=_regex_matcher(_UNIT_PATTERN)),
    HeadingRule(name="subsection_number", level=3, matcher=_numbered_heading_matcher(_SUBSECTION_NUMBER_PATTERN)),
    HeadingRule(name="section_number", level=2, matcher=_numbered_heading_matcher(_SECTION_NUMBER_PATTERN)),
    HeadingRule(name="all_caps", level=2, matcher=_all_caps_matcher),
    HeadingRule(name="title_case", level=3, matcher=_title_case_matcher),
]
