import re

from agents.study.intent.keyword_rules import DEFAULT_INTENT_KEYWORDS
from domain.entities.intent import Intent
from domain.interfaces.intent_classifier import IIntentClassifier

_DEFAULT_INTENT = Intent.EXPLAIN


class IntentClassifier(IIntentClassifier):
    """Rule-based intent detection: no LLM call, no retrieval - a single
    case-insensitive keyword match against the raw query decides the intent.
    Falls back to Intent.EXPLAIN when nothing matches, since an unrecognized
    study question is still most often asking for an explanation."""

    def __init__(self, intent_keywords: dict[Intent, tuple[str, ...]] | None = None) -> None:
        keywords = intent_keywords if intent_keywords is not None else DEFAULT_INTENT_KEYWORDS
        self._patterns = {
            intent: re.compile(r"\b(" + "|".join(re.escape(kw) for kw in kws) + r")\b", re.IGNORECASE)
            for intent, kws in keywords.items()
            if kws
        }

    def classify(self, query: str) -> Intent:
        for intent, pattern in self._patterns.items():
            if pattern.search(query):
                return intent
        return _DEFAULT_INTENT
