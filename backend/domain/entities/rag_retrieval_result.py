from dataclasses import dataclass

from domain.entities.scored_chunk import ScoredChunk
from domain.entities.source_citation import SourceCitation


@dataclass(frozen=True, slots=True)
class RagRetrievalResult:
    retrieved_chunks: tuple[ScoredChunk, ...]
    citations: tuple[SourceCitation, ...]
