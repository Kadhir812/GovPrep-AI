from domain.entities.intent import Intent

# Whole-word/whole-phrase, case-insensitive triggers per intent. Dict order is
# the match-priority order (see IntentClassifier): Compare/Example/Summarize
# are checked before Explain so a query like "compare X and give an example"
# resolves to the more specific ask instead of always falling through to the
# generic Explain keywords ("what is", "describe", ...).
DEFAULT_INTENT_KEYWORDS: dict[Intent, tuple[str, ...]] = {
    Intent.COMPARE: (
        "compare", "comparison", "difference", "differences", "versus", "vs",
        "distinguish", "contrast",
    ),
    Intent.EXAMPLE: (
        "example", "examples", "instance", "illustrate", "demonstrate", "sample",
    ),
    Intent.SUMMARIZE: (
        "summarize", "summarise", "summary", "overview", "recap", "in short",
        "in brief", "key points",
    ),
    Intent.EXPLAIN: (
        "explain", "describe", "define", "definition", "elaborate", "discuss",
        "what is", "what are", "how does", "how do", "why",
    ),
}
