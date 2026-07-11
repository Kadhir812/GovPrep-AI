from dataclasses import dataclass

from domain.entities.intent import Intent


@dataclass(frozen=True)
class IntentRule:
    """One weighted keyword/phrase trigger. `weight` lets ambiguous or
    generic triggers count for less than unambiguous ones instead of being
    excluded outright (see the "list" rule below)."""

    keyword: str
    weight: float = 1.0


# Whole-word/whole-phrase, case-insensitive triggers per intent. Dict order is
# the tie-break priority order (see IntentClassifier): Compare/Example/Summarize
# are listed before Explain so a query like "compare X and give an example"
# resolves to the more specific ask when scores tie, instead of always
# falling through to the generic Explain keywords ("what is", "describe", ...).
DEFAULT_INTENT_RULES: dict[Intent, tuple[IntentRule, ...]] = {
    Intent.COMPARE: (
        IntentRule("compare"),
        IntentRule("comparison"),
        IntentRule("difference"),
        IntentRule("differences"),
        IntentRule("versus"),
        IntentRule("vs"),
        IntentRule("distinguish"),
        IntentRule("differentiate"),
        IntentRule("contrast"),
    ),
    Intent.EXAMPLE: (
        IntentRule("example"),
        IntentRule("examples"),
        IntentRule("instance"),
        IntentRule("illustrate"),
        IntentRule("demonstrate"),
        IntentRule("sample"),
    ),
    Intent.SUMMARIZE: (
        IntentRule("summarize"),
        IntentRule("summarise"),
        IntentRule("summary"),
        IntentRule("overview"),
        IntentRule("recap"),
        IntentRule("in short"),
        IntentRule("in brief"),
        IntentRule("key points"),
        IntentRule("enumerate"),
        IntentRule("outline"),
        # Downweighted: "list" is also core Political Science subject matter
        # in this textbook series (Union List, State List, Concurrent List —
        # see query-processing.md), not just the generic "give me a list"
        # verb, so a bare match here shouldn't out-vote a stronger single
        # signal such as "what is" or "compare".
        IntentRule("list", weight=0.5),
    ),
    Intent.EXPLAIN: (
        IntentRule("explain"),
        IntentRule("describe"),
        IntentRule("define"),
        IntentRule("definition"),
        IntentRule("elaborate"),
        IntentRule("discuss"),
        IntentRule("what is"),
        IntentRule("what are"),
        IntentRule("how does"),
        IntentRule("how do"),
        IntentRule("why"),
        IntentRule("characteristics"),
    ),
}

# Backward-compatible plain-keyword view (no weights), derived from
# DEFAULT_INTENT_RULES so the two never drift apart.
DEFAULT_INTENT_KEYWORDS: dict[Intent, tuple[str, ...]] = {
    intent: tuple(rule.keyword for rule in rules) for intent, rules in DEFAULT_INTENT_RULES.items()
}
