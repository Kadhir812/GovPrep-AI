from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class VectorRecord:
    id: str
    embedding: list[float]
    text: str
    metadata: dict[str, str | int | float | bool]
