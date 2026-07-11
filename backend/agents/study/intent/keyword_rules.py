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
# the tie-break priority order (see IntentClassifier): every intent below is
# listed before Explain so a query like "compare X and give an example"
# resolves to the more specific ask when scores tie, instead of always
# falling through to the generic Explain keywords ("what is", "describe", ...).
#
# Study-mode keyword ownership (Phase 2 Module 1): SIMPLIFY/KEY_POINTS/
# SHORT_NOTES/REVISION_NOTES are new response-style intents added alongside
# the original four. Three phrases that used to live under SUMMARIZE
# ("key points", "outline", "enumerate" -> KEY_POINTS; "in brief" ->
# SHORT_NOTES) moved to the new intent that now owns that exact ask more
# specifically, so a query never scores two intents equally on the same
# phrase - see docs/study-modes.md for the full per-mode keyword table.
# SUMMARIZE keeps summarize/summarise/summary/overview/recap/"in short"/list
# and remains a fully working intent; it just isn't one of the 7 named study
# modes, so nothing above routes to it as a "mode" any more directly than it
# did before.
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
        # Downweighted: "list" is also core Political Science subject matter
        # in this textbook series (Union List, State List, Concurrent List —
        # see query-processing.md), not just the generic "give me a list"
        # verb, so a bare match here shouldn't out-vote a stronger single
        # signal such as "what is" or "compare".
        IntentRule("list", weight=0.5),
    ),
    Intent.SIMPLIFY: (
        IntentRule("simplify"),
        IntentRule("simplified"),
        IntentRule("simple terms"),
        IntentRule("in simple words"),
        IntentRule("simple words"),
        IntentRule("easy words"),
        IntentRule("in layman"),
        IntentRule("layman's terms"),
        IntentRule("easier to understand"),
    ),
    Intent.KEY_POINTS: (
        IntentRule("key points"),
        IntentRule("key point"),
        IntentRule("main points"),
        IntentRule("important points"),
        IntentRule("highlights"),
        IntentRule("bullet points"),
        IntentRule("pointwise"),
        IntentRule("point wise"),
        IntentRule("enumerate"),
        IntentRule("outline"),
    ),
    Intent.SHORT_NOTES: (
        IntentRule("short notes"),
        IntentRule("short note"),
        IntentRule("brief notes"),
        IntentRule("quick notes"),
        IntentRule("in brief"),
        IntentRule("briefly"),
        # Not "notes on" - that bare phrase is a substring of "revision
        # notes on X" / "exam notes on X" and would tie with (and, on dict
        # order, out-rank) REVISION_NOTES's own more specific phrases.
    ),
    Intent.REVISION_NOTES: (
        IntentRule("revision notes"),
        IntentRule("revision note"),
        IntentRule("exam notes"),
        IntentRule("revise"),
        IntentRule("for revision"),
        IntentRule("quick revision"),
        IntentRule("last minute revision"),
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
