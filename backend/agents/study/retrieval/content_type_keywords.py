# Whole-word/whole-phrase, case-insensitive triggers that route a query to a
# specific chunk content_type, independent of Intent (a question can be
# "explain"-flavored - the answer's phrasing - while also being glossary- or
# exercise-flavored - which chunks should even be searched). Checked in this
# order by FilterBuilder: Glossary before Exercise, both before the
# intent-based "concept" default, so a more specific content signal always
# wins over the generic fallback.
DEFAULT_GLOSSARY_KEYWORDS: tuple[str, ...] = (
    "glossary",
    "meaning of",
    "define",
    "definition",
    "term",
    "terminology",
    "vocabulary",
)

DEFAULT_EXERCISE_KEYWORDS: tuple[str, ...] = (
    "exercise",
    "exercises",
    "mcq",
    "mcqs",
    "multiple choice",
    "quiz",
    "practice question",
    "practice questions",
    "question bank",
)
