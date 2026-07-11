import re

from rag.retrieval.tokenizer import tokenize

# Generic document-structure words (not subject-specific) that appear inside
# the normalized "unit"/"section" metadata values themselves (e.g.
# normalize_metadata_value("UNIT 2 Political Theory") -> "unit_2_political_theory"),
# and pure numbering fragments (unit/section numbers). Both are schema
# artifacts, not content - stripping them keeps overlap scoring about actual
# topical words, and this rule is identical for every subject/textbook.
_STRUCTURAL_LABEL_TOKENS = frozenset({"unit", "section"})
_NUMERIC_TOKEN_PATTERN = re.compile(r"^\d+$")

# Precedence order, most specific first: a heading match is a stronger
# relevance signal than its (broader) section, which is stronger than its
# (broader still) unit. The first field with any overlap at all wins - see
# structural_relevance_score's docstring for why this isn't a sum.
_STRUCTURAL_FIELDS_BY_SPECIFICITY: tuple[str, ...] = ("heading", "section", "unit")


def _clean_structural_tokens(raw_value: str) -> set[str]:
    return {
        token
        for token in tokenize(raw_value)
        if token not in _STRUCTURAL_LABEL_TOKENS and not _NUMERIC_TOKEN_PATTERN.match(token)
    }


def _jaccard(keywords: set[str], structural_tokens: set[str]) -> float:
    if not keywords or not structural_tokens:
        return 0.0
    intersection = keywords & structural_tokens
    if not intersection:
        return 0.0
    union = keywords | structural_tokens
    return len(intersection) / len(union)


def structural_relevance_score(keywords: tuple[str, ...], metadata: dict[str, str | int | float | bool]) -> float:
    """Deterministic, generic structural-metadata relevance signal in
    [0.0, 1.0]. Compares query keywords against a chunk's already-stored
    heading/section/unit metadata (no new fields) via normalized
    (Jaccard) token overlap.

    Checks the most specific field first (heading), then section, then unit,
    and returns the *first* field with any overlap at all - not the sum, and
    not the max, of all three. Headings/sections/units are hierarchically
    nested (a chunk's unit title is often a substring-level generalization of
    its section title, which is itself broader than its heading), so summing
    every level would double-count one underlying topical match across
    nested levels; the more specific field is simply the stronger, more
    trustworthy signal, so it takes precedence outright rather than being
    blended with the broader ones.

    Purely generic token-set arithmetic - no textbook, subject, or keyword is
    hardcoded, so this holds identically for History, Economics, Geography,
    Science, Commerce, or Political Science content."""
    keyword_set = {keyword.lower() for keyword in keywords}
    if not keyword_set:
        return 0.0

    for field in _STRUCTURAL_FIELDS_BY_SPECIFICITY:
        raw_value = metadata.get(field)
        if not raw_value:
            continue
        structural_tokens = _clean_structural_tokens(str(raw_value))
        score = _jaccard(keyword_set, structural_tokens)
        if score > 0.0:
            return score
    return 0.0
