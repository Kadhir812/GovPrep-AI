from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ConversationTurn:
    user_query: str
    answer: str
