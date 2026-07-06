from abc import ABC, abstractmethod

from domain.entities.built_prompt import BuiltPrompt
from domain.entities.generated_answer import GeneratedAnswer


class IAnswerGenerator(ABC):
    @abstractmethod
    def generate(self, prompt: BuiltPrompt) -> GeneratedAnswer: ...
