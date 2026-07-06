import re

MAX_HEADING_LENGTH = 80
TERMINAL_PUNCTUATION = (".", ",", ";", ":")
_MARKDOWN_HEADING = re.compile(r"^(#{1,6})\s+(.*)")


def is_heading_like(line: str) -> bool:
    """Single-line predicate behind the plain-text heuristic: short, unpunctuated,
    capitalized. Shared with rag.structuring so the same rule isn't duplicated."""
    stripped = line.strip()
    if not stripped or len(stripped) > MAX_HEADING_LENGTH:
        return False
    if stripped.endswith(TERMINAL_PUNCTUATION):
        return False
    return stripped.isupper() or stripped.istitle()


def extract_headings(text: str) -> list[str]:
    """Heuristic heading detection for plain text: short, unpunctuated, capitalized lines."""
    return [line.strip() for line in text.splitlines() if is_heading_like(line)]


def extract_markdown_headings(text: str) -> list[str]:
    headings = []
    for line in text.splitlines():
        match = _MARKDOWN_HEADING.match(line.strip())
        if match:
            headings.append(match.group(2).strip())
    return headings
