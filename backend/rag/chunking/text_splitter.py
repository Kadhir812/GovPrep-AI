DEFAULT_SEPARATORS = [
    "\n\n",
    "\n###",
    "\n##",
    "\n#",
    "\n",
    ". ",
    "; ",
    ", ",
    " ",
    ""
]


def split_text(
    text: str,
    chunk_size: int,
    chunk_overlap: int,
    separators: list[str] | None = None,
) -> list[tuple[str, int]]:
    """Recursively split text on a priority list of separators, merging small
    pieces back up to chunk_size with a sliding chunk_overlap between chunks.

    Returns (piece_text, start_offset) pairs - start_offset is the piece's
    character position within the input `text`, so callers can map any piece
    back to exactly where it came from (e.g. resolving its source page)."""
    if not text:
        return []
    return _recursive_split(text, 0, separators or DEFAULT_SEPARATORS, chunk_size, chunk_overlap)


def _recursive_split(
    text: str, base_offset: int, separators: list[str], chunk_size: int, chunk_overlap: int
) -> list[tuple[str, int]]:
    separator = separators[-1]
    remaining_separators: list[str] = []
    for i, sep in enumerate(separators):
        if sep == "" or sep in text:
            separator = sep
            remaining_separators = separators[i + 1 :]
            break

    splits = text.split(separator) if separator else list(text)
    sep_len = len(separator)

    result: list[tuple[str, int]] = []
    pending: list[tuple[str, int]] = []
    cursor = base_offset
    for piece in splits:
        piece_offset = cursor
        cursor += len(piece) + sep_len
        if len(piece) <= chunk_size:
            pending.append((piece, piece_offset))
            continue
        if pending:
            result.extend(_merge_splits(pending, separator, chunk_size, chunk_overlap))
            pending = []
        if remaining_separators:
            result.extend(_recursive_split(piece, piece_offset, remaining_separators, chunk_size, chunk_overlap))
        else:
            result.append((piece, piece_offset))

    if pending:
        result.extend(_merge_splits(pending, separator, chunk_size, chunk_overlap))

    return result


def _merge_splits(
    splits: list[tuple[str, int]], separator: str, chunk_size: int, chunk_overlap: int
) -> list[tuple[str, int]]:
    sep_len = len(separator)
    merged: list[tuple[str, int]] = []
    current: list[tuple[str, int]] = []
    total = 0

    def pending_extra(piece_len: int) -> int:
        return piece_len + (sep_len if current else 0)

    for piece, offset in splits:
        piece_len = len(piece)
        if total + pending_extra(piece_len) > chunk_size:
            if current:
                merged.append((separator.join(text for text, _ in current), current[0][1]))
            # Shrink the carried window from the front: drop below chunk_overlap,
            # and keep dropping if the new piece would still overflow chunk_size.
            while current and (total > chunk_overlap or total + pending_extra(piece_len) > chunk_size):
                removed_text, _ = current[0]
                total -= len(removed_text) + (sep_len if len(current) > 1 else 0)
                current.pop(0)

        current.append((piece, offset))
        total += piece_len + (sep_len if len(current) > 1 else 0)

    if current:
        merged.append((separator.join(text for text, _ in current), current[0][1]))

    return merged
