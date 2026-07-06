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
) -> list[str]:
    """Recursively split text on a priority list of separators, merging small
    pieces back up to chunk_size with a sliding chunk_overlap between chunks."""
    if not text:
        return []
    return _recursive_split(text, separators or DEFAULT_SEPARATORS, chunk_size, chunk_overlap)


def _recursive_split(text: str, separators: list[str], chunk_size: int, chunk_overlap: int) -> list[str]:
    separator = separators[-1]
    remaining_separators: list[str] = []
    for i, sep in enumerate(separators):
        if sep == "" or sep in text:
            separator = sep
            remaining_separators = separators[i + 1 :]
            break

    splits = text.split(separator) if separator else list(text)

    result: list[str] = []
    pending: list[str] = []
    for piece in splits:
        if len(piece) <= chunk_size:
            pending.append(piece)
            continue
        if pending:
            result.extend(_merge_splits(pending, separator, chunk_size, chunk_overlap))
            pending = []
        if remaining_separators:
            result.extend(_recursive_split(piece, remaining_separators, chunk_size, chunk_overlap))
        else:
            result.append(piece)

    if pending:
        result.extend(_merge_splits(pending, separator, chunk_size, chunk_overlap))

    return result


def _merge_splits(splits: list[str], separator: str, chunk_size: int, chunk_overlap: int) -> list[str]:
    sep_len = len(separator)
    merged: list[str] = []
    current: list[str] = []
    total = 0

    def pending_extra(piece_len: int) -> int:
        return piece_len + (sep_len if current else 0)

    for piece in splits:
        piece_len = len(piece)
        if total + pending_extra(piece_len) > chunk_size:
            if current:
                merged.append(separator.join(current))
            # Shrink the carried window from the front: drop below chunk_overlap,
            # and keep dropping if the new piece would still overflow chunk_size.
            while current and (total > chunk_overlap or total + pending_extra(piece_len) > chunk_size):
                total -= len(current[0]) + (sep_len if len(current) > 1 else 0)
                current.pop(0)

        current.append(piece)
        total += piece_len + (sep_len if len(current) > 1 else 0)

    if current:
        merged.append(separator.join(current))

    return merged
