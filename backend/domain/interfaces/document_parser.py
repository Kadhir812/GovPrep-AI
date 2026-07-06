from abc import ABC, abstractmethod

from domain.entities.parsed_document import ParsedDocument


class IDocumentParser(ABC):
    """Facade-level parse step: dispatches by file_type, unlike IFileParser
    which is one format-specific implementation."""

    @abstractmethod
    def parse(self, content: bytes, filename: str, file_type: str) -> ParsedDocument: ...
