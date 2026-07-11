from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class MetadataFilter:
    """Backend-independent retrieval constraint: every entry in `equals` must
    match a chunk's stored metadata exactly, and every entry in `is_in` must
    match one of its listed values (AND semantics across all entries of both
    dicts; OR semantics within a single `is_in` value tuple - e.g.
    `is_in={"document_id": (a, b)}` scopes retrieval to either document).
    Both use the same flat `dict[str, str | int | float | bool]` value shape
    already produced by `build_chunk_metadata()` and stored on
    `IndexedChunk`/`ScoredChunk` - no backend-specific operators (Chroma's
    `where` syntax, etc.) appear here. A filter with both dicts empty matches
    everything, the same as passing `metadata_filter=None` to a search
    method."""

    equals: dict[str, str | int | float | bool] = field(default_factory=dict)
    is_in: dict[str, tuple[str | int | float | bool, ...]] = field(default_factory=dict)

    def matches(self, metadata: dict[str, str | int | float | bool]) -> bool:
        return all(metadata.get(key) == value for key, value in self.equals.items()) and all(
            metadata.get(key) in values for key, values in self.is_in.items()
        )

    def is_empty(self) -> bool:
        return not self.equals and not self.is_in

    def without(self, key: str) -> "MetadataFilter | None":
        """This filter minus one constraint key (wherever it appears), or None
        if nothing remains - lets a caller relax a single derived constraint
        (e.g. content_type) while keeping explicit scoping (e.g. document_id)
        intact, without ever assembling a new filter from scratch."""
        equals = {k: v for k, v in self.equals.items() if k != key}
        is_in = {k: v for k, v in self.is_in.items() if k != key}
        if not equals and not is_in:
            return None
        return MetadataFilter(equals=equals, is_in=is_in)
