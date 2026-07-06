from abc import ABC, abstractmethod

from domain.entities.built_prompt import BuiltPrompt
from domain.entities.scored_chunk import ScoredChunk


class IPromptBuilder(ABC):
    @abstractmethod
    def build(self, user_query: str, chunks: list[ScoredChunk]) -> BuiltPrompt: ...
