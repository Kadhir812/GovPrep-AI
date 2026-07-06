from abc import ABC, abstractmethod

from domain.entities.built_prompt import BuiltPrompt
from domain.entities.intent import Intent
from domain.entities.scored_chunk import ScoredChunk


class IStudyPromptBuilder(ABC):
    @abstractmethod
    def build(self, user_query: str, intent: Intent, chunks: list[ScoredChunk]) -> BuiltPrompt: ...
