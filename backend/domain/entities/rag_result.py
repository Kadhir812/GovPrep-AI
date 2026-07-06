from dataclasses import dataclass

from domain.entities.scored_chunk import ScoredChunk
from domain.entities.source_citation import SourceCitation


@dataclass(frozen=True, slots=True)
class RagResult:
    answer: str
    citations: tuple[SourceCitation, ...]
    retrieved_chunks: tuple[ScoredChunk, ...]
