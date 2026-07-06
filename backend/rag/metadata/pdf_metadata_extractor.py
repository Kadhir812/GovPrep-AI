import io
from pathlib import Path

from pypdf import PdfReader

from domain.entities.extracted_metadata import ExtractedMetadata
from domain.interfaces.metadata_extractor import IMetadataExtractor
from rag.metadata.language_detector import detect_language
from rag.parsing.pdf_parser import PdfParser


class PdfMetadataExtractor(IMetadataExtractor):
    def __init__(self) -> None:
        self._parser = PdfParser()

    def extract(self, content: bytes, filename: str) -> ExtractedMetadata:
        parsed = self._parser.parse(content, filename)
        info = PdfReader(io.BytesIO(content)).metadata

        title = (info.title.strip() if info and info.title else None) or None
        if not title:
            title = next((h for page in parsed.pages for h in page.headings), None)
        title = title or Path(filename).stem

        full_text = "\n".join(page.text for page in parsed.pages)

        return ExtractedMetadata(
            filename=filename,
            document_type="pdf",
            page_count=parsed.metadata.total_pages,
            title=title,
            language=detect_language(full_text),
            created_at=info.creation_date if info else None,
        )
