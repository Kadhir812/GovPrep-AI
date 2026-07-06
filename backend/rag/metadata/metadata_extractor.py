from core.exceptions.parsing import UnsupportedFileTypeError
from domain.entities.extracted_metadata import ExtractedMetadata
from domain.interfaces.document_metadata_extractor import IDocumentMetadataExtractor
from domain.interfaces.metadata_extractor import IMetadataExtractor
from rag.metadata.markdown_metadata_extractor import MarkdownMetadataExtractor
from rag.metadata.pdf_metadata_extractor import PdfMetadataExtractor
from rag.metadata.txt_metadata_extractor import TxtMetadataExtractor


class MetadataExtractor(IDocumentMetadataExtractor):
    def __init__(self) -> None:
        self._extractors: dict[str, IMetadataExtractor] = {
            "pdf": PdfMetadataExtractor(),
            "txt": TxtMetadataExtractor(),
            "markdown": MarkdownMetadataExtractor(),
        }

    def extract(self, content: bytes, filename: str, file_type: str) -> ExtractedMetadata:
        extractor = self._extractors.get(file_type)
        if extractor is None:
            raise UnsupportedFileTypeError(f"No metadata extractor registered for file type '{file_type}'")
        return extractor.extract(content, filename)
