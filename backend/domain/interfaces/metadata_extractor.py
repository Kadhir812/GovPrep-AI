from abc import ABC, abstractmethod

from domain.entities.extracted_metadata import ExtractedMetadata


class IMetadataExtractor(ABC):
    @abstractmethod
    def extract(self, content: bytes, filename: str) -> ExtractedMetadata: ...
