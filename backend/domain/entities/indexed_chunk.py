from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class IndexedChunk:
    """One chunk as it exists in a search index: id, display text, and
    filter-ready metadata - no score, since it isn't the result of a query yet."""

    id: str
    text: str
    metadata: dict[str, str | int | float | bool]
