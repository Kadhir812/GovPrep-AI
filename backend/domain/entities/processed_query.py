from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ProcessedQuery:
    original_query: str
    normalized_query: str
    keywords: tuple[str, ...]
