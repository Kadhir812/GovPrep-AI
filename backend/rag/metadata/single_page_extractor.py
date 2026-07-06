from pathlib import Path

from domain.entities.extracted_metadata import ExtractedMetadata
from domain.interfaces.file_parser import IFileParser
from domain.interfaces.metadata_extractor import IMetadataExtractor
from rag.metadata.language_detector import detect_language


class SinglePageMetadataExtractor(IMetadataExtractor):
    """Shared metadata logic for single-page formats (TXT, Markdown)."""

    def __init__(self, parser: IFileParser, document_type: str) -> None:
        self._parser = parser
        self._document_type = document_type

    def extract(self, content: bytes, filename: str) -> ExtractedMetadata:
        parsed = self._parser.parse(content, filename)
        page = parsed.pages[0]

        title = page.headings[0] if page.headings else self._first_line(page.text)
        title = title or Path(filename).stem

        return ExtractedMetadata(
            filename=filename,
            document_type=self._document_type,
            page_count=parsed.metadata.total_pages,
            title=title,
            language=detect_language(page.text),
            created_at=None,
        )

    @staticmethod
    def _first_line(text: str) -> str | None:
        return next((line.strip() for line in text.splitlines() if line.strip()), None)
