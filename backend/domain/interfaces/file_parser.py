from abc import ABC, abstractmethod

from domain.entities.parsed_document import ParsedDocument


class IFileParser(ABC):
    @abstractmethod
    def parse(self, content: bytes, filename: str) -> ParsedDocument: ...
