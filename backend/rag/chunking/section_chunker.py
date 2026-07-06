from rag.chunking.text_splitter import split_text
from rag.chunking.token_estimator import estimate_tokens, tokens_to_chars


def split_section_text(
    text: str,
    target_tokens: int,
    overlap_tokens: int,
    max_tokens: int,
    min_tokens: int,
) -> list[str]:
    """Split one logical section's text into token-bounded pieces. Reuses the
    existing character-based RecursiveSplitter unchanged — only its input (whole
    sections instead of whole pages) and the char budget (derived from the token
    targets) differ. A section that already fits within max_tokens is kept whole
    (never forced through the splitter), which is what keeps small tables,
    glossary blocks, and numbered lists intact."""
    if not text.strip():
        return []
    if estimate_tokens(text) <= max_tokens:
        return [text.strip()]

    chunk_size_chars = tokens_to_chars(target_tokens)
    overlap_chars = tokens_to_chars(overlap_tokens)
    pieces = [piece.strip() for piece in split_text(text, chunk_size_chars, overlap_chars) if piece.strip()]
    return _coalesce_small_pieces(pieces, min_tokens, max_tokens)


def _coalesce_small_pieces(pieces: list[str], min_tokens: int, max_tokens: int) -> list[str]:
    max_chars = tokens_to_chars(max_tokens)

    merged: list[str] = []
    buffer = ""
    for piece in pieces:
        candidate = f"{buffer}\n\n{piece}" if buffer else piece
        if buffer and len(candidate) > max_chars:
            merged.append(buffer)
            buffer = piece
        else:
            buffer = candidate
    if buffer:
        merged.append(buffer)

    coalesced: list[str] = []
    for piece in merged:
        if coalesced and estimate_tokens(piece) < min_tokens:
            candidate = f"{coalesced[-1]}\n\n{piece}"
            if len(candidate) <= max_chars:
                coalesced[-1] = candidate
                continue
        coalesced.append(piece)

    return coalesced
