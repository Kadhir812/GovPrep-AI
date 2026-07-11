from dataclasses import dataclass
from enum import Enum


class Intent(str, Enum):
    EXPLAIN = "explain"
    COMPARE = "compare"
    EXAMPLE = "example"
    SUMMARIZE = "summarize"


@dataclass(frozen=True)
class IntentPrediction:
    """Result of weighted intent classification: the winning intent plus its
    share of the total matched rule weight, in [0.0, 1.0]. 0.0 means no rule
    matched at all (intent falls back to a default rather than reflecting
    real evidence)."""

    intent: Intent
    confidence: float
