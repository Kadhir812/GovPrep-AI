from abc import ABC, abstractmethod

from domain.entities.extracted_metadata import ExtractedMetadata


class IDocumentMetadataExtractor(ABC):
    """Facade-level extract step: dispatches by file_type, unlike
    IMetadataExtractor which is one format-specific implementation."""

    @abstractmethod
    def extract(self, content: bytes, filename: str, file_type: str) -> ExtractedMetadata: ...
