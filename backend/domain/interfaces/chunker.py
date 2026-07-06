from abc import ABC, abstractmethod

from domain.entities.chunk import Chunk
from domain.entities.parsed_document import ParsedDocument


class IChunker(ABC):
    @abstractmethod
    def chunk(self, document: ParsedDocument) -> list[Chunk]: ...
