from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class BenchmarkQuestion:
    """One labeled item in a retrieval evaluation benchmark: a question plus
    the chunk ids a human has judged relevant to it. `relevance_grades` is
    optional graded relevance (for nDCG) keyed by chunk id - any id not
    present there defaults to binary relevance (1 if listed in
    `relevant_chunk_ids`, else 0), so a benchmark author only needs to supply
    grades where they actually differ from plain relevant/not-relevant."""

    question: str
    relevant_chunk_ids: tuple[str, ...]
    relevance_grades: dict[str, int] = field(default_factory=dict)

    def relevance_for(self, chunk_id: str) -> int:
        if chunk_id in self.relevance_grades:
            return self.relevance_grades[chunk_id]
        return 1 if chunk_id in self.relevant_chunk_ids else 0

    def relevance_by_id(self) -> dict[str, int]:
        graded = {chunk_id: 1 for chunk_id in self.relevant_chunk_ids}
        graded.update(self.relevance_grades)
        return graded
