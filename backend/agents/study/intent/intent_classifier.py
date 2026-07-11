import re

from agents.study.intent.keyword_rules import DEFAULT_INTENT_RULES, IntentRule
from domain.entities.intent import Intent, IntentPrediction
from domain.interfaces.intent_classifier import IIntentClassifier

_DEFAULT_INTENT = Intent.EXPLAIN


class _CompiledRule:
    __slots__ = ("pattern", "weight")

    def __init__(self, rule: IntentRule) -> None:
        self.pattern = re.compile(r"\b" + re.escape(rule.keyword) + r"\b", re.IGNORECASE)
        self.weight = rule.weight


class IntentClassifier(IIntentClassifier):
    """Weighted rule-based intent detection: no LLM call, no retrieval.
    Every keyword/phrase rule that matches the raw query adds its weight to
    that rule's intent, so a query can accumulate evidence for more than one
    intent at once instead of stopping at the first hit. The highest-scoring
    intent wins; its confidence is that intent's share of the total matched
    weight across all intents, in (0.0, 1.0]. Falls back to Intent.EXPLAIN
    with confidence 0.0 when nothing matches at all, since an unrecognized
    study question is still most often asking for an explanation. Ties are
    broken by DEFAULT_INTENT_RULES's own dict order (every other intent is
    listed before Explain, which stays last as the generic fallback),
    preserving the classifier's original first-match-wins behavior for the
    equally-weighted, single-keyword case."""

    def __init__(self, intent_rules: dict[Intent, tuple[IntentRule, ...]] | None = None) -> None:
        rules = intent_rules if intent_rules is not None else DEFAULT_INTENT_RULES
        self._compiled: dict[Intent, tuple[_CompiledRule, ...]] = {
            intent: tuple(_CompiledRule(rule) for rule in intent_rule_list)
            for intent, intent_rule_list in rules.items()
            if intent_rule_list
        }

    def classify(self, query: str) -> Intent:
        return self.classify_with_confidence(query).intent

    def classify_with_confidence(self, query: str) -> IntentPrediction:
        scores = self._score(query)
        total = sum(scores.values())
        if total <= 0:
            return IntentPrediction(intent=_DEFAULT_INTENT, confidence=0.0)

        winner = max(scores, key=lambda intent: scores[intent])
        return IntentPrediction(intent=winner, confidence=scores[winner] / total)

    def _score(self, query: str) -> dict[Intent, float]:
        scores: dict[Intent, float] = {intent: 0.0 for intent in self._compiled}
        for intent, rules in self._compiled.items():
            for rule in rules:
                if rule.pattern.search(query):
                    scores[intent] += rule.weight
        return scores
