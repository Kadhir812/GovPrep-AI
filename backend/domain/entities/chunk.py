from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Chunk:
    index: int
    text: str
    embed_text: str
    unit: str | None
    section: str | None
    heading: str | None
    heading_path: tuple[str, ...]
    content_type: str
    page_start: int
    page_end: int
    token_count: int
    subject: str = ""
