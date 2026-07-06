import re

_WHITESPACE_PATTERN = re.compile(r"\s+")


def collapse_whitespace(text: str) -> str:
    """Trim and collapse runs of whitespace (spaces, tabs, newlines) into one space."""
    return _WHITESPACE_PATTERN.sub(" ", text.strip())


def expand_abbreviations(text: str, abbreviations: dict[str, str]) -> str:
    """Replace whole-word abbreviation tokens (case-insensitive) with their
    expansion, e.g. "FR" -> "Fundamental Rights". Word-boundary matching means
    "fr" inside "for"/"friend" is never touched."""
    if not abbreviations:
        return text

    sorted_keys = sorted(abbreviations, key=len, reverse=True)
    pattern = re.compile(r"\b(" + "|".join(re.escape(key) for key in sorted_keys) + r")\b", re.IGNORECASE)
    lookup = {key.upper(): value for key, value in abbreviations.items()}
    return pattern.sub(lambda match: lookup[match.group(0).upper()], text)


def normalize_text(text: str, abbreviations: dict[str, str]) -> str:
    """Full normalization pipeline: collapse whitespace, expand abbreviations,
    lowercase. Abbreviations are expanded before lowercasing so the
    case-insensitive word-boundary match stays unambiguous."""
    collapsed = collapse_whitespace(text)
    expanded = expand_abbreviations(collapsed, abbreviations)
    return expanded.lower()
