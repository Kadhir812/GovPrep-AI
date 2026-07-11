"""Deterministic subject assignment for ingested textbooks.

Two mechanisms, both rule-based (no LLM, no retrieval):

1. **Book identification from the filename** (`infer_book_subject`): Samacheer
   Kalvi filenames name their subject ("Class_11_Political_Science_...",
   "Std_6_Social_Science_...", "indian-polity-..."). Single-subject books get
   that one subject stamped on every section.

2. **Subject-divider detection inside multi-subject books**
   (`assign_section_subjects`): Classes 6-10 Social Science books bundle
   History, Geography, Civics, and Economics into one volume, separated by
   full-page dividers whose extracted text is the bare subject name on its own
   line. The heading rules deliberately have no ALL-CAPS heuristic (see
   heading_rules.py), so those banner lines always survive as plain section
   *text* - they are detected here, after section building, and every section
   from a divider onward carries that divider's subject until the next one.

The table of contents also lists the subject names as standalone lines, which
would otherwise create four bogus boundaries in a row. Two deterministic
guards separate TOC mentions from real dividers:

1. **TOC context**: a banner whose following lines are contents entries
   (lines ending in a page number) is a TOC group header, not a divider.
2. **Cluster proximity**: two or more *distinct* subject banners within the
   same section and within one page's worth of text of each other are a
   listing (contents page without page numbers, "branches of social science"
   enumeration), never dividers - real dividers always land in different
   sections, separated by an entire discipline's chapters.
"""

import re
from dataclasses import dataclass, replace

from domain.entities.structured_document import DocumentSection

# The four subjects bundled into a Classes 6-10 Social Science volume.
MULTI_BOOK_SUBJECTS: tuple[str, ...] = ("history", "geography", "civics", "economics")

# Subject a section carries before the first divider (title pages, TOC,
# preface) in a multi-subject book - the book-level subject, honest about the
# fact that front matter belongs to no single discipline.
MULTI_BOOK_DEFAULT_SUBJECT = "social science"

# Fallback when the filename matches no known book family - "general" keeps
# the every-chunk-has-a-non-empty-subject guarantee without fabricating a
# discipline we didn't detect.
UNKNOWN_BOOK_SUBJECT = "general"

# A divider page's banner: the bare subject name alone on its line, in
# ALL CAPS (optional trailing colon survives some extractions). Uppercase-
# strict and exact-match by design, not merely case-insensitive whole-line -
# real Samacheer Kalvi divider pages consistently render the banner in caps
# ("HISTORY", "GEOGRAPHY", "CIVICS", "ECONOMICS"), while ordinary content
# that happens to echo a subject word standalone on its own line is
# consistently Title Case ("History" on an exercise page, "Geography" inside
# a wrapped unit title - both observed on the real Std 10 Social Science
# book, 2026-07-11 validation). Case-sensitive matching against a fixed
# alternation of literal uppercase strings *is* an exact equality check per
# candidate line - no separate normalization step is needed beyond what the
# `\s*:?\s*` trim already does. This never matches "History", "History of
# India", "UNIT 1 HISTORY", "GEOGRAPHY AND ENVIRONMENT", or any embedded
# occurrence - those fail either the exact-line-content requirement or the
# uppercase requirement.
_BANNER_PATTERN = re.compile(
    r"^\s*(?P<subject>" + "|".join(subject.upper() for subject in MULTI_BOOK_SUBJECTS) + r")\s*:?\s*$",
    re.MULTILINE,
)

# Filename fragment -> book subject, checked in order; first hit wins.
# "social science" must precede the four single subjects: a Social Science
# volume's filename would otherwise never reach the multi-subject branch.
_SINGLE_SUBJECT_FILENAME_RULES: tuple[tuple[str, str], ...] = (
    ("political science", "political science"),
    ("polity", "indian polity"),
    ("history", "history"),
    ("geography", "geography"),
    ("civics", "civics"),
    ("economics", "economics"),
)
_MULTI_SUBJECT_FILENAME_FRAGMENT = "social science"


@dataclass(frozen=True, slots=True)
class BookSubjectProfile:
    """What the filename tells us about a book's subject layout:
    `default_subject` applies to every section (single-subject book) or to
    the sections before the first divider (multi-subject book)."""

    default_subject: str
    multi_subject: bool


def _normalize_filename(filename: str) -> str:
    return " ".join(re.sub(r"[_\-.]+", " ", filename).lower().split())


def infer_book_subject(filename: str) -> BookSubjectProfile:
    """Identify the uploaded book family from its filename - deterministic
    substring rules over a separator-normalized, lowercased name. Recognized
    families: Classes 6-10 Social Science (multi-subject), Class 11/12
    Political Science, Indian Polity, and single-subject books named after
    one of the four Social Science disciplines. Anything else falls back to
    "general" so downstream metadata is never empty."""
    normalized = _normalize_filename(filename)

    if _MULTI_SUBJECT_FILENAME_FRAGMENT in normalized:
        return BookSubjectProfile(default_subject=MULTI_BOOK_DEFAULT_SUBJECT, multi_subject=True)

    for fragment, subject in _SINGLE_SUBJECT_FILENAME_RULES:
        if fragment in normalized:
            return BookSubjectProfile(default_subject=subject, multi_subject=False)

    return BookSubjectProfile(default_subject=UNKNOWN_BOOK_SUBJECT, multi_subject=False)


# TOC-context guard: how many of the banner's following non-empty lines to
# inspect, and how many of them must end in a digit (a contents entry's page
# number) for the banner to be judged a TOC group header.
_TOC_LOOKAHEAD_LINES = 5
_TOC_MIN_PAGE_NUMBERED_LINES = 2

# Cluster-proximity guard: two distinct banners in the same section closer
# than this (roughly one extracted page of characters) are a listing, not
# dividers. Real dividers are separated by an entire discipline's chapters
# (tens of thousands of characters) and land in different sections, so any
# threshold on the page scale works.
_LISTING_CLUSTER_WINDOW_CHARS = 3000


def _is_toc_group_header(section_text: str, banner_line_end: int) -> bool:
    """True when the lines right after the banner look like contents entries
    ("1. Ancient Civilizations ... 5") - lines ending in a page number."""
    following_lines = [line.strip() for line in section_text[banner_line_end:].splitlines() if line.strip()]
    inspected = following_lines[:_TOC_LOOKAHEAD_LINES]
    page_numbered = sum(1 for line in inspected if line[-1].isdigit())
    return page_numbered >= _TOC_MIN_PAGE_NUMBERED_LINES


def _divider_boundaries(sections: list[DocumentSection]) -> list[tuple[int, str]]:
    """(absolute offset, subject) for every banner judged to be a real
    subject divider, in document order. Applies the TOC-context guard per
    banner first, then drops same-section proximity clusters of distinct
    subjects. Both guards operate within one section only, so a real divider
    can never be suppressed by text in a different section."""
    boundaries: list[tuple[int, str]] = []
    for section in sections:
        candidates = [
            (match.start("subject"), match.group("subject").lower())
            for match in _BANNER_PATTERN.finditer(section.text)
            if not _is_toc_group_header(section.text, match.end("subject"))
        ]
        # Drop listings: a banner with a *different* subject's banner nearby
        # in the same section is an enumeration, not a divider. Same-subject
        # repetition nearby (a divider whose name echoes on the facing page)
        # is not a listing and survives.
        for index, (offset, subject) in enumerate(candidates):
            in_listing = any(
                other_subject != subject and abs(other_offset - offset) <= _LISTING_CLUSTER_WINDOW_CHARS
                for other_index, (other_offset, other_subject) in enumerate(candidates)
                if other_index != index
            )
            if not in_listing:
                boundaries.append((section.abs_start + offset, subject))
    return boundaries


def assign_section_subjects(sections: list[DocumentSection], filename: str) -> list[DocumentSection]:
    """Return new DocumentSection instances with `subject` populated - never
    empty. Single-subject books stamp the filename-derived subject on every
    section; multi-subject books switch subject at each detected divider
    boundary: a section belongs to the last divider at or before its own
    start, so a divider that *opens* a section covers that section, while a
    divider in the tail of a section (the usual case - the banner line lands
    after the previous subject's last content) applies from the next section
    onward. Sections before the first divider (title pages, TOC, preface)
    keep the book-level default."""
    profile = infer_book_subject(filename)

    if not profile.multi_subject:
        return [replace(section, subject=profile.default_subject) for section in sections]

    boundaries = _divider_boundaries(sections)

    tagged: list[DocumentSection] = []
    for section in sections:
        subject = profile.default_subject
        for boundary_offset, boundary_subject in boundaries:
            if boundary_offset <= section.abs_start:
                subject = boundary_subject
            else:
                break
        tagged.append(replace(section, subject=subject))
    return tagged
