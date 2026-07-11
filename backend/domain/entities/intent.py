from dataclasses import dataclass
from enum import Enum


class Intent(str, Enum):
    EXPLAIN = "explain"
    COMPARE = "compare"
    EXAMPLE = "example"
    SUMMARIZE = "summarize"
    # Study modes (Phase 2 Module 1, docs/study-modes.md): response-style
    # intents added alongside the four above - same weighted keyword-rule
    # engine, same FilterBuilder/prompt-routing mechanism, no new code path.
    SIMPLIFY = "simplify"
    KEY_POINTS = "key_points"
    SHORT_NOTES = "short_notes"
    REVISION_NOTES = "revision_notes"


@dataclass(frozen=True)
class IntentPrediction:
    """Result of weighted intent classification: the winning intent plus its
    share of the total matched rule weight, in [0.0, 1.0]. 0.0 means no rule
    matched at all (intent falls back to a default rather than reflecting
    real evidence)."""

    intent: Intent
    confidence: float
