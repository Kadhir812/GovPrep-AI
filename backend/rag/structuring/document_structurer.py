from domain.entities.parsed_document import ParsedDocument, ParsedPage
from domain.entities.structured_document import DocumentSection, Heading, StructuredDocument
from domain.interfaces.document_structurer import IDocumentStructurer
from rag.structuring.content_type_rules import (
    DEFAULT_CONTENT_TYPE,
    DEFAULT_CONTENT_TYPE_KEYWORDS,
    FRONT_MATTER_CONTENT_TYPE,
)
from rag.structuring.heading_rules import DEFAULT_HEADING_RULES, HeadingRule

_PAGE_JOINER = "\n\n"
PageBounds = tuple[int, int, int]  # (page_number, start_offset, end_offset) within the combined text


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
        return StructuredDocument(metadata=document.metadata, sections=sections)

    def _combine_pages(self, pages: list[ParsedPage]) -> tuple[str, list[PageBounds]]:
        parts: list[str] = []
        bounds: list[PageBounds] = []
        cursor = 0
        for index, page in enumerate(pages):
            start = cursor
            parts.append(page.text)
            cursor += len(page.text)
            bounds.append((page.number, start, cursor))
            if index < len(pages) - 1:
                parts.append(_PAGE_JOINER)
                cursor += len(_PAGE_JOINER)
        return "".join(parts), bounds

    def _page_for_offset(self, offset: int, page_bounds: list[PageBounds]) -> int:
        if not page_bounds:
            return 1
        for number, start, end in page_bounds:
            if start <= offset < end:
                return number
        # Offset landed in an inter-page joiner (or past the last page's end):
        # attribute it to the nearest preceding page.
        preceding = [number for number, start, _ in page_bounds if start <= offset]
        return preceding[-1] if preceding else page_bounds[0][0]

    def _detect_headings(self, text: str, page_bounds: list[PageBounds]) -> list[Heading]:
        headings: list[Heading] = []
        cursor = 0
        for line in text.splitlines(keepends=True):
            stripped_line = line.rstrip("\n")
            for rule in self._heading_rules:
                title = rule.matcher(stripped_line)
                if title:
                    start = cursor
                    end = cursor + len(stripped_line)
                    headings.append(
                        Heading(
                            title=title,
                            level=rule.level,
                            page=self._page_for_offset(start, page_bounds),
                            start_offset=start,
                            end_offset=end,
                        )
                    )
                    break
            cursor += len(line)
        return headings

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
        title = heading_path[-1].title.lower()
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
        return DocumentSection(
            heading_path=heading_path,
            text=text.strip(),
            content_type=content_type,
            page_start=page_start,
            page_end=max(page_start, page_end),
        )
