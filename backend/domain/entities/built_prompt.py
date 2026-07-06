from dataclasses import dataclass

from domain.entities.citation import Citation


@dataclass(frozen=True, slots=True)
class BuiltPrompt:
    system_prompt: str
    user_prompt: str
    citations: tuple[Citation, ...]
