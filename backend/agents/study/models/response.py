from dataclasses import dataclass

from domain.entities.scored_chunk import ScoredChunk
from domain.entities.source_citation import SourceCitation


@dataclass(frozen=True, slots=True)
class StudyAgentResponse:
    answer: str
    citations: tuple[SourceCitation, ...]
    related_topics: tuple[str, ...]
    retrieved_chunks: tuple[ScoredChunk, ...]
    confidence_score: float
