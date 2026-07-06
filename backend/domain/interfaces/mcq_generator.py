from abc import ABC, abstractmethod

from domain.entities.generated_mcq import GeneratedMcq
from domain.entities.scored_chunk import ScoredChunk


class IMcqGenerator(ABC):
    @abstractmethod
    def generate(
        self, chunks: list[ScoredChunk], subject: str, chapter: str, difficulty: str, question_count: int
    ) -> list[GeneratedMcq]: ...
