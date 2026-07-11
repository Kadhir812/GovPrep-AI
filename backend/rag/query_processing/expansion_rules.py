# Pluggable default expansion table (same swappable-data pattern as
# abbreviations.py) - each key is a single-token, already-lowercased query
# keyword (matching ProcessedQuery.keywords' shape); values are related
# terms/phrases to broaden retrieval with. This default table is
# Political-Science-flavored (this project's current textbook subject) but
# is fully replaceable per subject via QueryExpander's constructor - the
# expansion mechanism itself has no subject-specific logic.
DEFAULT_EXPANSION_RULES: dict[str, tuple[str, ...]] = {
    "state": ("government", "population", "territory", "sovereignty", "nation"),
    "democracy": (
        "representative democracy",
        "direct democracy",
        "political participation",
        "public opinion",
    ),
    "rights": ("fundamental rights", "human rights", "civil liberties", "duties"),
    "constitution": ("fundamental law", "constituent assembly", "amendment", "preamble"),
    "federalism": ("centre-state relations", "union list", "state list", "concurrent list"),
    "justice": ("social justice", "equality", "rule of law", "distributive justice"),
}
