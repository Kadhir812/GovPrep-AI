from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class GeneratedMcq:
    question_text: str
    options: tuple[str, ...]
    correct_answer: str
    topic: str | None
    difficulty: str
