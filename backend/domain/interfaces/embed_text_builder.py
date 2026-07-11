from abc import ABC, abstractmethod

from domain.entities.chunk import Chunk
from domain.entities.document import Document


class IEmbedTextBuilder(ABC):
    @abstractmethod
    def apply(self, document: Document, chunks: list[Chunk]) -> list[Chunk]: ...
