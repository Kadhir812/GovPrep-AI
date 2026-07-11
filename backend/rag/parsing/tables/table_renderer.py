"""Render an ExtractedTable into its two representations.

Markdown is the structured form - stored as the table chunk's `text`, so the
LLM sees real table structure in prompts. Plain text is the lexical form -
used as the table chunk's embedding body. BM25 needs no separate plain form:
its tokenizer (rag/retrieval/tokenizer.py, `[a-z0-9]+`) strips all markdown
syntax, so keyword search over the stored markdown sees exactly the cell
words. Both renderings come from the same ExtractedTable, never from separate
extraction passes."""

from domain.entities.extracted_table import ExtractedTable

_CELL_SEPARATOR = " – "


def _clean_cell(cell: str) -> str:
    """Single-line, pipe-free cell text: markdown table cells cannot contain
    newlines or unescaped pipes."""
    return " ".join(cell.replace("|", "/").split())


def render_markdown(table: ExtractedTable) -> str:
    header = [_clean_cell(cell) for cell in table.header]
    lines = [
        "| " + " | ".join(header) + " |",
        "|" + "|".join("---" for _ in header) + "|",
    ]
    for row in table.rows:
        cells = [_clean_cell(cell) for cell in row]
        # Pad short rows (merged/spanning cells extract as missing trailing
        # cells) so every markdown row has the header's column count.
        cells += [""] * (len(header) - len(cells))
        lines.append("| " + " | ".join(cells[: len(header)]) + " |")
    return "\n".join(lines)


def render_plain_text(table: ExtractedTable) -> str:
    """One line per data row. Two-column tables read as natural pairs
    ("Article 14 – Equality"); wider tables label each cell with its column
    header ("Site: Harappa – River: Ravi – State: Punjab") so the words a
    student would search for co-occur with their column's meaning."""
    lines: list[str] = []
    for row in table.rows:
        cells = [_clean_cell(cell) for cell in row]
        if not any(cells):
            continue
        if len(table.header) == 2 and len(cells) >= 2:
            first_label = _clean_cell(table.header[0])
            lines.append(f"{first_label} {cells[0]}{_CELL_SEPARATOR}{cells[1]}".strip())
            continue
        labeled = [
            f"{_clean_cell(header)}: {cell}" if _clean_cell(header) else cell
            for header, cell in zip(table.header, cells)
            if cell
        ]
        lines.append(_CELL_SEPARATOR.join(labeled))
    return "\n\n".join(lines)
