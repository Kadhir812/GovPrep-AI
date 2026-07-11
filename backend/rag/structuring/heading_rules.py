import re
from collections.abc import Callable
from dataclasses import dataclass

from rag.parsing.heading_utils import TERMINAL_PUNCTUATION

# (stripped line, is_standalone_block_line) -> heading title or None. The
# standalone flag is computed by the caller from the surrounding blank lines:
# a line that is its own paragraph block cannot carry glued prose, so its
# title is taken whole instead of tail-trimmed.
HeadingMatcher = Callable[[str, bool], str | None]

_NUMBERED_HEADING_MAX_LENGTH = 100
# A real heading title is short; longer matches are prose that happens to
# start with a heading-shaped marker. Unit banners are exempt (matched by
# _regex_matcher, which takes the whole line).
_MAX_TITLE_WORDS = 12
_TITLE_CONNECTORS = {
    "a",
    "against",
    "an",
    "and",
    "as",
    "at",
    "between",
    "by",
    "for",
    "from",
    "in",
    "into",
    "is",
    "of",
    "on",
    "or",
    "over",
    "the",
    "through",
    "to",
    "under",
    "upon",
    "with",
    "within",
    "without",
}

# Standalone block names that are real structure in educational textbooks:
# they own the content that follows them until the next heading. Deliberately
# a whitelist - decorative labels (Activity, Case Study, Conversation, Do You
# Know, Learning Objectives, figure captions, ...) match no rule at all and so
# stay inside their parent section as plain content.
# Deliberately excludes supplementary blocks (References, Reference books,
# Further readings, Bibliography, Appendix, Download Link, ICT Corner, ...):
# those are decorations that must stay inside the current parent section, so
# they simply match no rule.
DEFAULT_SEMANTIC_HEADINGS: tuple[str, ...] = (
    "introduction",
    "glossary",
    "summary",
    "conclusion",
    "important terms",
    "key points",
    "review questions",
    "exercises",
    "evaluation",
)


@dataclass(frozen=True, slots=True)
class HeadingRule:
    """One entry in a heading-detection strategy: a name (for debugging/config
    overrides), the hierarchy level it represents (1 = highest, e.g. Unit), and a
    matcher that returns the heading title for a line or None.

    require_capitalized_body: only accept the match when the next non-empty
    line starts with a capital/digit/quote. Real body text after a heading
    does; a lowercase continuation means the "heading" was just a wrapped
    phrase (a reference-list title wrapping as "An Introduction / to /
    Political Theory" must not turn "Introduction" into a section).

    require_block_start: only accept the match when the previous line is
    blank (the line starts its paragraph block). Used by the single-letter
    alphabetical rules, where a mid-paragraph line-wrap can put a person's
    initial at line start ("... Prof." / "A. Appadurai defined ...") - real
    alphabetical headings begin their own block."""

    name: str
    level: int
    matcher: HeadingMatcher
    require_capitalized_body: bool = False
    require_block_start: bool = False


def _regex_matcher(pattern: re.Pattern[str], max_length: int = _NUMBERED_HEADING_MAX_LENGTH) -> HeadingMatcher:
    def match(line: str, standalone: bool = False) -> str | None:
        stripped = line.strip()
        if not stripped or len(stripped) > max_length or stripped.endswith(TERMINAL_PUNCTUATION):
            return None
        return stripped if pattern.match(stripped) else None

    return match


def _numbered_heading_matcher(
    pattern: re.Pattern[str],
    max_length: int = _NUMBERED_HEADING_MAX_LENGTH,
    min_title_words: int = 1,
) -> HeadingMatcher:
    def match(line: str, standalone: bool = False) -> str | None:
        stripped = line.strip()
        if not stripped or len(stripped) > max_length or stripped.endswith(TERMINAL_PUNCTUATION):
            return None
        match_result = pattern.match(stripped)
        if not match_result:
            return None
        number = match_result.group("number").rstrip(".")
        raw_title = match_result.group("title")
        # A standalone block line carries no glued prose, so keep the title
        # whole - trimming would amputate lowercase tails that are legitimate
        # title vocabulary ("II. Answer the following questions very shortly").
        title = " ".join(raw_title.split()) if standalone else _trim_numbered_heading_tail(raw_title)
        # _trim_numbered_heading_tail only validates words *after* the first
        # (it only breaks once `kept` is non-empty), so a numbered *data*
        # value immediately followed by a lowercase unit word ("65.6 percent
        # women.", "50.8 million tonnes in 1950-51") survives untouched and
        # gets mistaken for a real "N.N Title" heading. A real heading's
        # title always starts on a capitalized/digit-led word, so require
        # that here too - the same is_title_word test the trimmer itself uses.
        if title:
            first_core = _core_word(title.split()[0])
            if first_core and not (
                first_core[:1].isupper() or first_core.isupper() or any(char.isdigit() for char in first_core)
            ):
                return None
        if len(title.split()) > _MAX_TITLE_WORDS:
            title = _trim_numbered_heading_tail(raw_title)
            if len(title.split()) > _MAX_TITLE_WORDS:
                return None
        # A title ending in a connector or auxiliary verb is an incomplete
        # wrapped phrase whose continuation landed in another block ("a.
        # Reconciliation of local autonomy with" / "national unity.") - a list
        # item, not a heading. Real heading titles end on a content word.
        if title and _core_word(title.split()[-1]).lower() in _NON_TERMINAL_TITLE_WORDS:
            return None
        if title and len(title.split()) < min_title_words:
            return None
        return f"{number} {title}" if title else None

    return match


# Words a real heading title never ends on: connectors plus auxiliary verbs.
# Used to reject incomplete wrapped phrases promoted from list items.
_NON_TERMINAL_TITLE_WORDS = frozenset(_TITLE_CONNECTORS) | {
    "am", "are", "be", "been", "being", "can", "could", "had", "has", "have",
    "may", "might", "must", "shall", "should", "was", "were", "will", "would",
}


def _core_word(word: str) -> str:
    return word.strip("()[]{}:;,.!?\"'“”‘’")


def _trim_numbered_heading_tail(title: str) -> str:
    """Trim body text accidentally merged onto a numbered heading line.

    PyMuPDF can flatten two-column textbook text so a line starts with a real
    heading and then continues with the first body sentence. For numbered
    headings, keep the title-like prefix and drop the prose-like tail.

    A lowercase word that is neither a connector nor capitalized still belongs
    to the title when a title-like word follows within the next two words
    ("Relationship with other Social Sciences", "Society, state and
    Government"): short lowercase bridges inside a capitalized run are title
    vocabulary, while a lowercase run continuing to the end is prose.
    """
    words = title.split()
    cores = [word.strip("()[]{}:;,.!?\"'“”‘’") for word in words]
    kept: list[str] = []
    for index, word in enumerate(words):
        core = cores[index]
        if not core:
            continue
        lower_core = core.lower()
        is_title_word = core[:1].isupper() or core.isupper() or any(char.isdigit() for char in core)
        if kept and lower_core not in _TITLE_CONNECTORS and not is_title_word:
            upcoming = [later for later in cores[index + 1 :] if later][:2]
            if not any(later[:1].isupper() or any(char.isdigit() for char in later) for later in upcoming):
                break
        kept.append(word)

    while kept and kept[-1].strip("()[]{}:;,.!?\"'“”‘’").lower() in _TITLE_CONNECTORS:
        kept.pop()

    return " ".join(kept).strip()


def _semantic_heading_matcher(names: tuple[str, ...]) -> HeadingMatcher:
    """Matches a line that consists solely of one whitelisted block name
    (case-insensitive, optional trailing colon). Whole-line match only, so a
    sentence mentioning "glossary" mid-prose can never become a heading."""
    normalized_names = {" ".join(name.lower().split()) for name in names}

    def match(line: str, standalone: bool = False) -> str | None:
        stripped = line.strip().rstrip(":").strip()
        if not stripped:
            return None
        return stripped if " ".join(stripped.lower().split()) in normalized_names else None

    return match


_UNIT_PATTERN = re.compile(r"^(?:UNIT|CHAPTER)\s+\d+\b", re.IGNORECASE)
_SUBSECTION_NUMBER_PATTERN = re.compile(r"^(?P<number>\d{1,2}\.\d{1,2}\.\d{1,2})\.?\s+(?P<title>\S.*)$")
_SECTION_NUMBER_PATTERN = re.compile(r"^(?P<number>\d{1,2}\.\d{1,2})\.?\s+(?P<title>\S.*)$")
# Roman-numeral subsections ("I. Traditional Approaches" / "i. Philosophical
# Approach"). Line-start + dot separator + a space + capitalized title, so:
# inline numerals ("World War II", "Article IV") never match (no dot at line
# start), and option lists inside quizzes ("i) ...") never match (no dot).
_ROMAN_UPPER_PATTERN = re.compile(r"^(?P<number>[IVX]{1,4})\.\s+(?P<title>[A-Z].*)$")
_ROMAN_LOWER_PATTERN = re.compile(r"^(?P<number>[ivx]{1,4})\.\s+(?P<title>[A-Z].*)$")
# Alphabetical headings ("A. Union List" / "b. Directive Principles"). The
# (?!\.) guard keeps person initials at line start ("J. B. Kripalani ...")
# from matching: there the "title" would itself begin with another initial.
_ALPHA_UPPER_PATTERN = re.compile(r"^(?P<number>[A-Z])\.\s+(?P<title>[A-Z](?!\.).*)$")
_ALPHA_LOWER_PATTERN = re.compile(r"^(?P<number>[a-z])\.\s+(?P<title>[A-Z](?!\.).*)$")

# The decorative unit opener in Samacheer Kalvi PDFs never survives extraction
# as a clean "UNIT n Title" line, so _UNIT_PATTERN alone can't fire. Two forms
# observed across the series:
#   - split banner (e.g. Class 11): "UNIT" on its own line, then "1 Introduction
#     of Political Science" on the next
#   - trailing banner (e.g. Class 12): title first with the badge number last,
#     always as the first line of the unit's opener page, sometimes with the
#     title words scrambled/concatenated by two-column extraction
#     ("Constitution of India Unit 1", "Unit MachineryAdministrativein India 6")
_SPLIT_UNIT_BANNER = re.compile(
    r"^([ \t]*(?:UNIT|CHAPTER))[ \t]*\n(?:[ \t]*\n)?[ \t]*(\d{1,2}[ \t]+\S[^\n]*)",
    re.IGNORECASE | re.MULTILINE,
)
# Same split banner but with the number after the title on the second line
# ("UNIT" / "Political Developments in Tamilnadu 14").
_SPLIT_UNIT_BANNER_TRAILING = re.compile(
    r"^([ \t]*(?:UNIT|CHAPTER))[ \t]*\n(?:[ \t]*\n)?[ \t]*(\S[^\n]*?)[ \t]+(\d{1,2})[ \t]*$",
    re.IGNORECASE | re.MULTILINE,
)
# Fully split banner: label, badge number, and title each on their own line
# ("UNIT" / "1" / "Introduction of Political Science") - what block-based
# extraction produces when the decorative badge is its own text block.
_SPLIT_UNIT_BANNER_THREE_LINE = re.compile(
    r"^([ \t]*(?:UNIT|CHAPTER))[ \t]*\n(?:[ \t]*\n)?[ \t]*(\d{1,2})[ \t]*\n(?:[ \t]*\n)?[ \t]*(\S[^\n]*)",
    re.IGNORECASE | re.MULTILINE,
)
_TRAILING_UNIT_BANNER = re.compile(
    r"^(?P<before>.*?)\b(?P<label>Unit|Chapter)\b(?P<after>.*?)\s+(?P<number>\d{1,2})\s*$", re.IGNORECASE
)
_CAMEL_BOUNDARY = re.compile(r"(?<=[a-z])(?=[A-Z])")


_ROMAN_VALUES = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5, "vi": 6, "vii": 7, "viii": 8, "ix": 9, "x": 10}
_LINE_START_ROMAN = re.compile(r"^[ \t]*(?P<numeral>[ivx]{1,4}|[IVX]{1,4})\.[ \t]+(?=[A-Z])")
_MIDLINE_ROMAN = re.compile(r"(?<=[ \t])(?P<numeral>[ivx]{1,4}|[IVX]{1,4})\.[ \t]+(?=[A-Z])")


def _roman_value(numeral: str) -> int | None:
    return _ROMAN_VALUES.get(numeral.lower())


def split_merged_roman_headings(page_text: str) -> str:
    """Recover roman-numeral headings that two-column extraction merged onto
    one line. A mid-line marker is only promoted to its own line when it is the
    exact successor (same case) of the roman heading currently in progress -
    "i. Fear of Punishment ii. Patriotism iii. ..." splits fully, while an
    arbitrary "<numeral>." in prose matches no active sequence and is left
    alone. For markers glued after prose from the other column, the preceding
    word must also be lowercase, so inline numerals ("World War II. ...",
    "Article IV. ...") can never split: their preceding word is capitalized."""
    lines: list[str] = []
    last_value: int | None = None
    last_lower: bool | None = None

    for line in page_text.splitlines():
        start = _LINE_START_ROMAN.match(line)
        if start:
            last_value = _roman_value(start.group("numeral"))
            last_lower = start.group("numeral").islower()

        while last_value is not None:
            split_at = None
            for match in _MIDLINE_ROMAN.finditer(line):
                if start and match.start() < start.end():
                    continue
                numeral = match.group("numeral")
                if numeral.islower() != last_lower or _roman_value(numeral) != last_value + 1:
                    continue
                preceding_word = line[: match.start()].split()[-1] if line[: match.start()].split() else ""
                if not start and (not preceding_word or not preceding_word[:1].islower()):
                    continue
                split_at = match.start()
                break
            if split_at is None:
                break
            lines.append(line[:split_at].rstrip())
            line = line[split_at:]
            start = _LINE_START_ROMAN.match(line)
            last_value = _roman_value(start.group("numeral")) if start else None
            last_lower = start.group("numeral").islower() if start else None

        lines.append(line)

    return "\n".join(lines)


_WRAP_ELIGIBLE_PATTERNS = (
    _SUBSECTION_NUMBER_PATTERN,
    _SECTION_NUMBER_PATTERN,
    _ROMAN_UPPER_PATTERN,
    _ROMAN_LOWER_PATTERN,
    _ALPHA_UPPER_PATTERN,
    _ALPHA_LOWER_PATTERN,
)
_NORMALIZED_SEMANTIC_HEADINGS = frozenset(" ".join(name.lower().split()) for name in DEFAULT_SEMANTIC_HEADINGS)


def _matches_heading_shape(stripped_line: str) -> bool:
    if _UNIT_PATTERN.match(stripped_line):
        return True
    if " ".join(stripped_line.rstrip(":").lower().split()) in _NORMALIZED_SEMANTIC_HEADINGS:
        return True
    return any(pattern.match(stripped_line) for pattern in _WRAP_ELIGIBLE_PATTERNS)


_BARE_SECTION_NUMBER = re.compile(r"^[ \t]*\d{1,2}\.\d{1,2}[ \t]*$")


def merge_split_section_numbers(page_text: str) -> str:
    """Join a line that is only a bare section number with the title line
    directly below it ("6.8" / "How to evaluate the performance") - some
    layouts put the decimal number in its own text span, which block
    extraction then emits as its own line. Only fires when the next line
    follows immediately (same block) and starts capitalized, so standalone
    decimals inside statistics blocks are never touched."""
    lines = page_text.splitlines()
    merged: list[str] = []
    index = 0
    while index < len(lines):
        line = lines[index]
        next_line = lines[index + 1].strip() if index + 1 < len(lines) else ""
        if (
            _BARE_SECTION_NUMBER.match(line)
            and next_line
            and next_line[0].isupper()
            and len(line.strip()) + 1 + len(next_line) <= _NUMBERED_HEADING_MAX_LENGTH
        ):
            merged.append(f"{line.strip()} {next_line}")
            index += 2
            continue
        merged.append(line)
        index += 1
    return "\n".join(merged)


def merge_wrapped_heading_lines(page_text: str) -> str:
    """Re-join a numbered heading that the PDF itself wrapped over two
    physical lines ("1.5 Approaches to the Study of Political" / "Science").
    Line-by-line heading matching would otherwise keep only the first line as
    the title and leak the continuation into body content.

    Block boundaries survive extraction as blank lines, so a merge happens
    only when the pair is provably a standalone wrapped heading: the heading
    line starts its block, the continuation ends the same block, starts
    capitalized, is not itself a heading, and the merged line still matches a
    numbered-heading shape without terminal punctuation or exceeding the
    length budget. Body paragraphs are separate blocks, so their first line
    can never be pulled into a heading."""
    lines = page_text.splitlines()
    merged: list[str] = []
    index = 0
    while index < len(lines):
        line = lines[index]
        stripped = line.strip()
        starts_block = not merged or not merged[-1].strip()
        while starts_block and stripped and not stripped.endswith(TERMINAL_PUNCTUATION):
            continuation = lines[index + 1].strip() if index + 1 < len(lines) else ""
            ends_block = index + 2 >= len(lines) or not lines[index + 2].strip()
            if not (
                continuation
                and ends_block
                and continuation[0].isupper()
                and not _matches_heading_shape(continuation)
                and any(pattern.match(stripped) for pattern in _WRAP_ELIGIBLE_PATTERNS)
            ):
                break
            candidate = f"{stripped} {continuation}"
            if (
                len(candidate) > _NUMBERED_HEADING_MAX_LENGTH
                or candidate.endswith(TERMINAL_PUNCTUATION)
                or not any(pattern.match(candidate) for pattern in _WRAP_ELIGIBLE_PATTERNS)
            ):
                break
            line = stripped = candidate
            index += 1
        merged.append(line)
        index += 1
    return "\n".join(merged)


_LABEL_CONNECTORS = frozenset(
    ("the", "a", "an", "of", "in", "to", "for", "on", "at", "by", "with", "from", "as", "and", "or", "its", "this", "that", "their", "our", "your")
)


def _trailing_semantic_label_pattern(names: tuple[str, ...]) -> re.Pattern[str]:
    alternation = "|".join(re.escape(name) for name in sorted(names, key=len, reverse=True))
    return re.compile(rf"^(?P<prefix>.+\S)[ \t]+(?P<label>(?:{alternation}))[ \t]*$", re.IGNORECASE | re.MULTILINE)


_TRAILING_SEMANTIC_LABEL = _trailing_semantic_label_pattern(DEFAULT_SEMANTIC_HEADINGS)


def split_trailing_semantic_labels(page_text: str) -> str:
    """Two-column extraction can glue a semantic block header onto the end of
    the other column's prose ("... implementation of governmental Glossary").
    Move the label onto its own line so the semantic rule can see it - but only
    when the preceding word is lowercase prose and not an article/connector, so
    a wrapped sentence ("... refer to the Glossary") is never split."""

    def replace(match: re.Match[str]) -> str:
        label = match.group("label")
        prefix = match.group("prefix")
        last_word = prefix.split()[-1].strip("\"'()[],;:").lower()
        if not label[:1].isupper():
            return match.group(0)
        if not last_word or not last_word[-1].islower() or last_word in _LABEL_CONNECTORS:
            return match.group(0)
        return f"{prefix}\n{label}"

    return _TRAILING_SEMANTIC_LABEL.sub(replace, page_text)


def normalize_unit_banners(page_text: str) -> str:
    """Rewrite both extracted unit-banner forms into the one-line "UNIT n Title"
    shape _UNIT_PATTERN matches. The trailing form is only rewritten on the
    first line of a page, which is where opener pages place it - body lines
    that happen to mention "Unit" elsewhere are left alone."""
    text = _SPLIT_UNIT_BANNER_THREE_LINE.sub(r"\1 \2 \3", page_text)
    text = _SPLIT_UNIT_BANNER.sub(r"\1 \2", text)
    text = _SPLIT_UNIT_BANNER_TRAILING.sub(r"\1 \3 \2", text)

    first, separator, rest = text.partition("\n")
    stripped = first.strip()
    if 0 < len(stripped) <= _NUMBERED_HEADING_MAX_LENGTH:
        match = _TRAILING_UNIT_BANNER.match(stripped)
        if match:
            title = f"{match.group('before')} {match.group('after')}".strip()
            title = " ".join(_CAMEL_BOUNDARY.sub(" ", title).split())
            if title:
                first = f"{match.group('label').upper()} {match.group('number')} {title}"
    return first + separator + rest

# Default strategy: only unambiguous structural markers create sections -
# unit/chapter banners, decimal-numbered sections, roman/alphabetical
# subsections, and a whitelist of standalone semantic block names. There are
# deliberately no ALL-CAPS / Title-Case heuristics: those matched decorative
# callout titles ("ARISTOTLE ON HAPPINESS", "Case Study") and diagram text, so
# anything not matching the rules below now stays inside its parent section as
# content instead of becoming a false heading. Generic across structured
# educational textbooks (Samacheer Kalvi, NCERT, ...); nothing is
# subject-specific, and callers can inject their own rule list.
DEFAULT_HEADING_RULES: list[HeadingRule] = [
    HeadingRule(name="unit", level=1, matcher=_regex_matcher(_UNIT_PATTERN)),
    HeadingRule(name="subsection_number", level=3, matcher=_numbered_heading_matcher(_SUBSECTION_NUMBER_PATTERN)),
    HeadingRule(name="section_number", level=2, matcher=_numbered_heading_matcher(_SECTION_NUMBER_PATTERN)),
    HeadingRule(
        name="semantic_block",
        level=2,
        matcher=_semantic_heading_matcher(DEFAULT_SEMANTIC_HEADINGS),
        require_capitalized_body=True,
    ),
    HeadingRule(name="roman_upper", level=3, matcher=_numbered_heading_matcher(_ROMAN_UPPER_PATTERN)),
    HeadingRule(name="roman_lower", level=4, matcher=_numbered_heading_matcher(_ROMAN_LOWER_PATTERN)),
    # min_title_words=2: a single-letter marker with a one-word title is
    # almost always an initialed person's name from a list or table ("K.
    # Kamaraj", "C. Rajaji"), not a heading.
    HeadingRule(name="alpha_upper", level=4, matcher=_numbered_heading_matcher(_ALPHA_UPPER_PATTERN, min_title_words=2), require_block_start=True),
    HeadingRule(name="alpha_lower", level=5, matcher=_numbered_heading_matcher(_ALPHA_LOWER_PATTERN, min_title_words=2), require_block_start=True),
]
