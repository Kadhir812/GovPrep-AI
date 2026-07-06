from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ScoredChunk:
    chunk_id: str
    text: str
    metadata: dict[str, str | int | float | bool]
    score: float
