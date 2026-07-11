from domain.entities.extracted_table import ExtractedTable
from rag.parsing.tables.table_renderer import render_markdown, render_plain_text


def _table(header: tuple[str, ...], rows: tuple[tuple[str, ...], ...]) -> ExtractedTable:
    return ExtractedTable(header=header, rows=rows, page_start=1, page_end=1, extractor="test")


def test_markdown_renders_header_separator_and_rows():
    table = _table(("Article", "Fundamental Right"), (("14", "Equality"), ("19", "Freedom")))

    assert render_markdown(table) == (
        "| Article | Fundamental Right |\n"
        "|---|---|\n"
        "| 14 | Equality |\n"
        "| 19 | Freedom |"
    )


def test_markdown_cells_are_single_line_and_pipe_free():
    table = _table(("A", "B"), (("multi\nline", "has|pipe"),))

    markdown = render_markdown(table)

    assert "| multi line | has/pipe |" in markdown


def test_markdown_pads_short_rows_from_merged_cells():
    """A merged/spanning cell extracts as a missing trailing cell - the
    rendered row must still have the header's column count."""
    table = _table(("Site", "River", "State"), (("Harappa", "Ravi"),))

    assert render_markdown(table).splitlines()[-1] == "| Harappa | Ravi |  |"


def test_plain_text_two_column_table_reads_as_pairs():
    """The docs' example shape: 'Article 14 – Equality'."""
    table = _table(("Article", "Fundamental Right"), (("14", "Equality"), ("21", "Right to Life")))

    assert render_plain_text(table) == "Article 14 – Equality\n\nArticle 21 – Right to Life"


def test_plain_text_wider_table_labels_cells_with_headers():
    table = _table(("Site", "River", "State"), (("Harappa", "Ravi", "Punjab"),))

    assert render_plain_text(table) == "Site: Harappa – River: Ravi – State: Punjab"


def test_plain_text_skips_entirely_empty_rows():
    table = _table(("A", "B"), (("", ""), ("1", "one")))

    assert render_plain_text(table) == "A 1 – one"


def test_both_renderings_come_from_the_same_extraction():
    """Same ExtractedTable in, same cell words out of both representations."""
    table = _table(("Article", "Right"), (("14", "Equality"),))

    markdown_words = set(render_markdown(table).replace("|", " ").replace("-", " ").split())
    plain_words = set(render_plain_text(table).replace("–", " ").split())

    assert {"Article", "14", "Equality"} <= markdown_words
    assert {"Article", "14", "Equality"} <= plain_words
