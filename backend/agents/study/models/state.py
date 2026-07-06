from typing import NotRequired, TypedDict

from agents.study.models.conversation_turn import ConversationTurn
from domain.entities.processed_query import ProcessedQuery
from domain.entities.scored_chunk import ScoredChunk
from domain.entities.source_citation import SourceCitation


class StudyAgentState(TypedDict):
    user_query: str
    conversation_history: list[ConversationTurn]
    topic: NotRequired[str | None]
    processed_query: NotRequired[ProcessedQuery | None]
    retrieved_chunks: NotRequired[list[ScoredChunk]]
    answer: NotRequired[str | None]
    citations: NotRequired[list[SourceCitation]]
