from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class SourceCitation:
    chunk_id: str
    document_name: str
    section: str | None
    page: str
