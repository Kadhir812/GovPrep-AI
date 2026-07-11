import re

from domain.entities.parsed_document import ParsedDocument, ParsedPage
from domain.entities.structured_document import DocumentSection, Heading, PageBounds, StructuredDocument
from domain.interfaces.document_structurer import IDocumentStructurer
from rag.structuring.content_type_rules import (
    DEFAULT_CONTENT_TYPE,
    DEFAULT_CONTENT_TYPE_KEYWORDS,
    FRONT_MATTER_CONTENT_TYPE,
)
from rag.structuring.heading_rules import (
    DEFAULT_HEADING_RULES,
    HeadingRule,
    merge_split_section_numbers,
    merge_wrapped_heading_lines,
    normalize_unit_banners,
    split_merged_roman_headings,
    split_trailing_semantic_labels,
)
from rag.structuring.subject_rules import assign_section_subjects

_PAGE_JOINER = "\n\n"


def page_for_offset(offset: int, page_bounds: list[PageBounds] | tuple[PageBounds, ...]) -> int:
    """Resolve an absolute character offset (in a document's combined text) to
    its page number - shared by section-level page ranges here and
    chunk-level (sub-section) page ranges in recursive_chunker.py, so both
    resolve offsets the same way."""
    if not page_bounds:
        return 1
    for number, start, end in page_bounds:
        if start <= offset < end:
            return number
    # Offset landed in an inter-page joiner (or past the last page's end):
    # attribute it to the nearest preceding page.
    preceding = [number for number, start, _ in page_bounds if start <= offset]
    return preceding[-1] if preceding else page_bounds[0][0]

# Genuine PDF artifacts - the only lines the structurer is allowed to drop.
# Everything else, including decorative callouts and diagram text, is content.
_ARTIFACT_LINE_PATTERNS = (
    re.compile(r"^\s*\d{1,4}\s*$"),  # standalone page-number line
    re.compile(r"\.indd\s+\d+|\d{2}/\d{2}/\d{4}\s+\d{2}:\d{2}"),  # print/InDesign metadata + timestamps
    re.compile(r"^\s*(?:https?://|www\.)\S+\s*$", re.IGNORECASE),  # URL-only line
)
# A short identical line repeated on this fraction of pages (min 3) is a
# running header/footer, not content.
_REPEATED_LINE_MIN_PAGES = 3
_REPEATED_LINE_PAGE_FRACTION = 0.2
_REPEATED_LINE_MAX_LENGTH = 80
_UNIT_BANNER_LINE = re.compile(r"^(?:UNIT|CHAPTER)$", re.IGNORECASE)


class DocumentStructurer(IDocumentStructurer):
    def __init__(
        self,
        heading_rules: list[HeadingRule] | None = None,
        content_type_keywords: dict[str, tuple[str, ...]] | None = None,
    ) -> None:
        self._heading_rules = list(heading_rules) if heading_rules is not None else list(DEFAULT_HEADING_RULES)
        self._content_type_keywords = (
            dict(content_type_keywords) if content_type_keywords is not None else dict(DEFAULT_CONTENT_TYPE_KEYWORDS)
        )

    def structure(self, document: ParsedDocument) -> StructuredDocument:
        combined_text, page_bounds = self._combine_pages(document.pages)
        headings = self._detect_headings(combined_text, page_bounds)
        sections = self._build_sections(combined_text, headings, page_bounds)
        # Subject assignment runs after section building so it sees final
        # section boundaries: book-level subject from the filename, plus
        # divider-page boundaries for multi-subject Social Science books
        # (see subject_rules.py). Guarantees every section a non-empty subject.
        sections = assign_section_subjects(sections, document.metadata.filename)
        return StructuredDocument(metadata=document.metadata, sections=sections, page_bounds=tuple(page_bounds))

    def _combine_pages(self, pages: list[ParsedPage]) -> tuple[str, list[PageBounds]]:
        repeated_lines = self._collect_repeated_lines(pages)
        parts: list[str] = []
        bounds: list[PageBounds] = []
        cursor = 0
        for index, page in enumerate(pages):
            start = cursor
            page_text = normalize_unit_banners(
                split_trailing_semantic_labels(
                    split_merged_roman_headings(
                        merge_wrapped_heading_lines(
                            merge_split_section_numbers(self._drop_artifact_lines(page.text, repeated_lines))
                        )
                    )
                )
            )
            parts.append(page_text)
            cursor += len(page_text)
            bounds.append((page.number, start, cursor))
            if index < len(pages) - 1:
                parts.append(_PAGE_JOINER)
                cursor += len(_PAGE_JOINER)
        return "".join(parts), bounds

    @staticmethod
    def _edge_line_indices(lines: list[str]) -> set[int]:
        """Indices of the first and last two non-empty lines of a page - the
        only positions where running headers/footers occur. Recurring labels
        mid-page (e.g. "ACTIVITY") are content and never eligible."""
        non_empty = [index for index, line in enumerate(lines) if line.strip()]
        return set(non_empty[:2] + non_empty[-2:])

    def _collect_repeated_lines(self, pages: list[ParsedPage]) -> frozenset[str]:
        """Short edge lines recurring verbatim across many pages are running
        headers/footers."""
        threshold = max(_REPEATED_LINE_MIN_PAGES, int(len(pages) * _REPEATED_LINE_PAGE_FRACTION))
        counts: dict[str, int] = {}
        for page in pages:
            lines = page.text.splitlines()
            edge_values = {lines[index].strip() for index in self._edge_line_indices(lines)}
            for line in edge_values:
                if 0 < len(line) <= _REPEATED_LINE_MAX_LENGTH:
                    counts[line] = counts.get(line, 0) + 1
        return frozenset(line for line, count in counts.items() if count >= threshold)

    def _drop_artifact_lines(self, page_text: str, repeated_lines: frozenset[str]) -> str:
        lines = page_text.splitlines()
        edge_indices = self._edge_line_indices(lines)
        kept: list[str] = []
        previous_nonempty = ""
        for index, line in enumerate(lines):
            stripped = line.strip()
            # A standalone number directly after a bare "UNIT"/"CHAPTER" line is
            # the unit badge, not a page number - normalize_unit_banners needs it.
            is_badge_number = stripped.isdigit() and _UNIT_BANNER_LINE.match(previous_nonempty) is not None
            if not is_badge_number:
                if index in edge_indices and stripped in repeated_lines:
                    continue
                if any(pattern.search(stripped) for pattern in _ARTIFACT_LINE_PATTERNS):
                    continue
            kept.append(line)
            if stripped:
                previous_nonempty = stripped
        return "\n".join(kept)

    def _page_for_offset(self, offset: int, page_bounds: list[PageBounds]) -> int:
        return page_for_offset(offset, page_bounds)

    # Inside an exercise-type section (Evaluation, ...), single-letter and
    # lowercase-roman markers are answer options ("a. Right to liberty"), not
    # structure. Uppercase-roman question groups ("I. Choose the correct
    # answer") remain real headings.
    _EXERCISE_SUPPRESSED_RULES = frozenset({"alpha_upper", "alpha_lower", "roman_lower"})

    def _detect_headings(self, text: str, page_bounds: list[PageBounds]) -> list[Heading]:
        lines = text.splitlines(keepends=True)
        detected: list[tuple[Heading, str]] = []
        cursor = 0
        for index, line in enumerate(lines):
            stripped_line = line.rstrip("\n")
            block_start = index == 0 or not lines[index - 1].strip()
            block_end = index + 1 >= len(lines) or not lines[index + 1].strip()
            standalone = block_start and block_end
            for rule in self._heading_rules:
                if rule.require_block_start and not block_start:
                    continue
                title = rule.matcher(stripped_line, standalone)
                if title:
                    if rule.require_capitalized_body and not self._next_line_starts_capitalized(lines, index):
                        continue
                    start = cursor
                    end = cursor + len(stripped_line)
                    detected.append(
                        (
                            Heading(
                                title=title,
                                level=rule.level,
                                page=self._page_for_offset(start, page_bounds),
                                start_offset=start,
                                end_offset=end,
                            ),
                            rule.name,
                        )
                    )
                    break
            cursor += len(line)
        return self._suppress_exercise_option_headings(detected)

    def _suppress_exercise_option_headings(self, detected: list[tuple[Heading, str]]) -> list[Heading]:
        exercise_keywords = self._content_type_keywords.get("exercise", ())
        headings: list[Heading] = []
        stack: list[Heading] = []
        for heading, rule_name in detected:
            while stack and stack[-1].level >= heading.level:
                stack.pop()
            inside_exercise = any(
                any(keyword in ancestor.title.lower() for keyword in exercise_keywords) for ancestor in stack
            )
            if inside_exercise and rule_name in self._EXERCISE_SUPPRESSED_RULES:
                continue
            stack.append(heading)
            headings.append(heading)
        return headings

    @staticmethod
    def _next_line_starts_capitalized(lines: list[str], index: int) -> bool:
        for line in lines[index + 1 :]:
            stripped = line.strip()
            if stripped:
                return stripped[0].isupper() or stripped[0].isdigit() or stripped[0] in "\"'“‘(["
        return True

    def _build_sections(
        self, text: str, headings: list[Heading], page_bounds: list[PageBounds]
    ) -> list[DocumentSection]:
        sections: list[DocumentSection] = []

        first_start = headings[0].start_offset if headings else len(text)
        front_matter = text[:first_start]
        if front_matter.strip():
            sections.append(
                self._make_section((), front_matter, FRONT_MATTER_CONTENT_TYPE, 0, first_start, page_bounds)
            )

        stack: list[Heading] = []
        for position, heading in enumerate(headings):
            while stack and stack[-1].level >= heading.level:
                stack.pop()
            stack.append(heading)

            segment_start = heading.end_offset
            segment_end = headings[position + 1].start_offset if position + 1 < len(headings) else len(text)
            segment_text = text[segment_start:segment_end]
            if not segment_text.strip():
                continue

            heading_path = tuple(stack)
            content_type = self._classify_content_type(heading_path)
            sections.append(
                self._make_section(heading_path, segment_text, content_type, segment_start, segment_end, page_bounds)
            )

        return sections

    def _classify_content_type(self, heading_path: tuple[Heading, ...]) -> str:
        # Leaf to root, so a subsection inherits its ancestors' type when its
        # own title says nothing ("Evaluation > I Choose ..." is exercise),
        # while a specific leaf still wins over a generic parent.
        for heading in reversed(heading_path):
            title = heading.title.lower()
            for content_type, keywords in self._content_type_keywords.items():
                if any(keyword in title for keyword in keywords):
                    return content_type
        return DEFAULT_CONTENT_TYPE

    def _make_section(
        self,
        heading_path: tuple[Heading, ...],
        text: str,
        content_type: str,
        abs_start: int,
        abs_end: int,
        page_bounds: list[PageBounds],
    ) -> DocumentSection:
        page_start = self._page_for_offset(abs_start, page_bounds)
        page_end = self._page_for_offset(max(abs_start, abs_end - 1), page_bounds)
        # text.strip() may drop leading whitespace, so the section's stored
        # abs_start (the offset of text[0] post-strip) must account for it -
        # otherwise a chunker resolving pages from this offset plus a local
        # in-text position would be off by however many chars were stripped.
        leading_stripped = len(text) - len(text.lstrip())
        return DocumentSection(
            heading_path=heading_path,
            text=text.strip(),
            content_type=content_type,
            page_start=page_start,
            page_end=max(page_start, page_end),
            abs_start=abs_start + leading_stripped,
        )
