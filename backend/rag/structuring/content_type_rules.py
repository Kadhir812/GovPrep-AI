DEFAULT_CONTENT_TYPE = "concept"
FRONT_MATTER_CONTENT_TYPE = "front_matter"

# Keyword match is against the deepest heading in a section's path, lower-cased,
# substring search. These section labels (Evaluation/Exercise, Glossary, Activity)
# are standard across the whole Samacheer Kalvi series, not tied to one subject.
DEFAULT_CONTENT_TYPE_KEYWORDS: dict[str, tuple[str, ...]] = {
    "exercise": ("evaluation", "exercise", "activity", "debate", "case study"),
    "glossary": ("glossary",),
}
