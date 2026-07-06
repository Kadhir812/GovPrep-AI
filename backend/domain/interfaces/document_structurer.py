from abc import ABC, abstractmethod

from domain.entities.parsed_document import ParsedDocument
from domain.entities.structured_document import StructuredDocument


class IDocumentStructurer(ABC):
    @abstractmethod
    def structure(self, document: ParsedDocument) -> StructuredDocument: ...
