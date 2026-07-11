import pymupdf

from domain.entities.parsed_document import DocumentMetadata, ParsedDocument, ParsedPage
from domain.interfaces.file_parser import IFileParser
from rag.parsing.heading_utils import extract_headings
from rag.parsing.text_cleaning import clean_document_pages

# A text block covering at least this fraction of the page width is treated as
# full-width (single-column) content that closes the current column band.
_FULL_WIDTH_FRACTION = 0.55
_Block = tuple[float, float, float, float, str]  # x0, y0, x1, y1, text


class PdfParser(IFileParser):
    def parse(self, content: bytes, filename: str) -> ParsedDocument:
        with pymupdf.open(stream=content, filetype="pdf") as document:
            raw_texts = [self._extract_page_text(page) for page in document]

        cleaned_texts = clean_document_pages(raw_texts)

        pages = [
            ParsedPage(number=number, text=text, headings=extract_headings(text))
            for number, text in enumerate(cleaned_texts, start=1)
        ]

        metadata = DocumentMetadata(filename=filename, file_type="pdf", total_pages=len(pages))
        return ParsedDocument(metadata=metadata, pages=pages)

    @staticmethod
    def _extract_page_text(page: pymupdf.Page) -> str:
        """Column-aware extraction in real reading order.

        `get_text(sort=True)` orders *lines* strictly top-to-bottom, which
        zips a two-column textbook page together line-by-line - right-column
        headings end up glued mid-line into left-column prose. Instead, text
        blocks are grouped into vertical bands separated by full-width blocks,
        and each band is emitted column by column, left to right, each column
        top to bottom. Every text block is included exactly once, so content
        is never lost.

        Blocks are joined with a blank line so each PDF text block survives as
        its own paragraph: downstream structuring relies on that boundary to
        tell a heading's own wrapped continuation line apart from the start of
        an adjacent body paragraph."""
        page_width = page.rect.width or 1.0
        blocks: list[_Block] = [
            (x0, y0, x1, y1, text)
            for x0, y0, x1, y1, text, _block_no, block_type in page.get_text("blocks")
            if block_type == 0 and text.strip()
        ]
        blocks.sort(key=lambda block: (block[1], block[0]))

        bands: list[list[_Block]] = []
        columns: list[_Block] = []
        for block in blocks:
            if (block[2] - block[0]) >= _FULL_WIDTH_FRACTION * page_width:
                if columns:
                    bands.append(columns)
                    columns = []
                bands.append([block])
            else:
                columns.append(block)
        if columns:
            bands.append(columns)

        parts: list[str] = []
        for band in bands:
            for column in PdfParser._cluster_columns(band):
                parts.extend(block[4].rstrip() for block in column)
        return "\n\n".join(parts)

    @staticmethod
    def _cluster_columns(band: list[_Block]) -> list[list[_Block]]:
        """Group a band's blocks into columns by horizontal overlap.

        Blocks whose x-ranges overlap belong to the same column; a gap between
        x-ranges is a gutter. No assumption about column count or a page
        midline, so asymmetric two-column layouts and three-column layouts
        order correctly, and a single-column band degenerates to one cluster.
        Clusters are returned left to right, each sorted top to bottom."""
        clusters: list[tuple[float, list[_Block]]] = []  # (right edge so far, blocks)
        for block in sorted(band, key=lambda b: (b[0], b[1])):
            if clusters and block[0] < clusters[-1][0]:
                right_edge, members = clusters[-1]
                members.append(block)
                clusters[-1] = (max(right_edge, block[2]), members)
            else:
                clusters.append((block[2], [block]))
        return [sorted(members, key=lambda b: (b[1], b[0])) for _, members in clusters]
