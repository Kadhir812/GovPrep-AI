from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Citation:
    marker: str
    chunk_id: str
    label: str
