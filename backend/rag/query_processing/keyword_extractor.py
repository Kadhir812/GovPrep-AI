import re

_WORD_PATTERN = re.compile(r"[a-z0-9]+")

# Generic English function words plus a few instructional exam-question verbs.
# Deliberately excludes words that are themselves political-science subject
# matter in this textbook series (e.g. "state", "list" - as in "State List",
# "Union List") even though they'd be plausible stopwords elsewhere.
_STOPWORDS = frozenset(
    {
        "a", "an", "the", "and", "or", "but", "if", "of", "in", "on", "to", "for",
        "is", "are", "was", "were", "be", "been", "being", "do", "does", "did",
        "what", "which", "who", "whom", "whose", "when", "where", "why", "how",
        "with", "about", "as", "by", "from", "at", "into", "than", "that", "this",
        "these", "those", "it", "its", "their", "his", "her", "you", "your",
        "under", "over", "through", "during", "before", "after", "between",
        "within", "without", "against", "among",
        "explain", "describe", "define", "discuss", "elaborate", "outline",
        "write", "answer", "give", "mention",
    }
)

_MIN_KEYWORD_LENGTH = 2


def extract_keywords(normalized_query: str) -> list[str]:
    """Tokenize an already-normalized (lowercased) query and drop stopwords,
    very short tokens, and duplicates, preserving first-seen order."""
    keywords: list[str] = []
    seen: set[str] = set()
    for token in _WORD_PATTERN.findall(normalized_query):
        if len(token) < _MIN_KEYWORD_LENGTH or token in _STOPWORDS or token in seen:
            continue
        seen.add(token)
        keywords.append(token)
    return keywords
