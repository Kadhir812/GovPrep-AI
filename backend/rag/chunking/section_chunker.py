from rag.chunking.text_splitter import split_text
from rag.chunking.token_estimator import estimate_tokens, tokens_to_chars


def split_section_text(
    text: str,
    target_tokens: int,
    overlap_tokens: int,
    max_tokens: int,
    min_tokens: int,
) -> list[tuple[str, int, int]]:
    """Split one logical section's text into token-bounded pieces. Reuses the
    existing character-based RecursiveSplitter unchanged — only its input (whole
    sections instead of whole pages) and the char budget (derived from the token
    targets) differ. A section that already fits within max_tokens is kept whole
    (never forced through the splitter), which is what keeps small tables,
    glossary blocks, and numbered lists intact.

    Returns (piece_text, start_offset, end_offset) triples - offsets are the
    piece's character span within `text` (end_offset exclusive), tracked
    explicitly rather than derived from re-joined text length: coalescing
    below joins fragments with a synthetic "\\n\\n" separator that may differ
    from whatever actually separated them in the source, so computing
    end_offset as start_offset + len(merged_text) would silently drift by the
    separator-length difference. Combined with the section's own absolute
    offset, a caller can resolve exactly which page(s) this specific piece -
    not the whole section - spans."""
    if not text.strip():
        return []
    if estimate_tokens(text) <= max_tokens:
        stripped = text.strip()
        start = len(text) - len(text.lstrip())
        return [(stripped, start, start + len(stripped))]

    chunk_size_chars = tokens_to_chars(target_tokens)
    overlap_chars = tokens_to_chars(overlap_tokens)
    raw_pieces = split_text(text, chunk_size_chars, overlap_chars)
    pieces: list[tuple[str, int, int]] = []
    for piece, offset in raw_pieces:
        stripped = piece.strip()
        if not stripped:
            continue
        leading = len(piece) - len(piece.lstrip())
        pieces.append((stripped, offset + leading, offset + leading + len(stripped)))
    return _coalesce_small_pieces(pieces, min_tokens, max_tokens)


def _coalesce_small_pieces(
    pieces: list[tuple[str, int, int]], min_tokens: int, max_tokens: int
) -> list[tuple[str, int, int]]:
    max_chars = tokens_to_chars(max_tokens)

    merged: list[tuple[str, int, int]] = []
    buffer_text = ""
    buffer_start = 0
    buffer_end = 0
    for piece, start, end in pieces:
        candidate = f"{buffer_text}\n\n{piece}" if buffer_text else piece
        if buffer_text and len(candidate) > max_chars:
            merged.append((buffer_text, buffer_start, buffer_end))
            buffer_text, buffer_start, buffer_end = piece, start, end
        else:
            if not buffer_text:
                buffer_start = start
            buffer_text = candidate
            buffer_end = end
    if buffer_text:
        merged.append((buffer_text, buffer_start, buffer_end))

    coalesced: list[tuple[str, int, int]] = []
    for piece, start, end in merged:
        if coalesced and estimate_tokens(piece) < min_tokens:
            prev_text, prev_start, prev_end = coalesced[-1]
            candidate = f"{prev_text}\n\n{piece}"
            if len(candidate) <= max_chars:
                coalesced[-1] = (candidate, prev_start, end)
                continue
        coalesced.append((piece, start, end))

    return coalesced
