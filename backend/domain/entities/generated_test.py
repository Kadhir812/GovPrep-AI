from dataclasses import dataclass

from domain.entities.question import Question
from domain.entities.test import Test


@dataclass(frozen=True, slots=True)
class GeneratedTest:
    test: Test
    questions: tuple[Question, ...]
