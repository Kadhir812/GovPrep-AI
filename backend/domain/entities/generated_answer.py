from dataclasses import dataclass

from domain.entities.citation import Citation


@dataclass(frozen=True, slots=True)
class GeneratedAnswer:
    answer: str
    sufficient_evidence: bool
    citations: tuple[Citation, ...]
    model: str
