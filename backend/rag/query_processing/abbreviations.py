# Political-science exam query abbreviations. Keys are matched case-insensitively
# as whole words (see normalizer.expand_abbreviations) - add more entries here
# without touching QueryProcessor.
DEFAULT_ABBREVIATIONS: dict[str, str] = {
    "FR": "Fundamental Rights",
    "DPSP": "Directive Principles",
}
