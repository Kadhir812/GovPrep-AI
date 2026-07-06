from abc import ABC, abstractmethod

from domain.entities.scored_chunk import ScoredChunk
from domain.entities.source_citation import SourceCitation


class ICitationGenerator(ABC):
    @abstractmethod
    def generate(
        self, chunks: list[ScoredChunk], document_names: dict[str, str] | None = None
    ) -> list[SourceCitation]: ...
