from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Embedding:
    chunk_index: int
    vector: list[float]
    model: str
