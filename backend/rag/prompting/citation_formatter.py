def build_citation_label(metadata: dict[str, str | int | float | bool]) -> str:
    """Turn a chunk's flat structural metadata (see
    DocumentIngestionPipeline._build_vector_metadata) into a human-readable
    source label, e.g. "8.1 Liberalism, Pages 100-102". Falls back gracefully
    when a field is missing rather than raising - citation labels are
    best-effort display text, not a validated contract."""
    label_parts: list[str] = []

    section = metadata.get("section") or metadata.get("heading") or metadata.get("unit")
    if section:
        label_parts.append(str(section))

    page_start = metadata.get("page_start")
    page_end = metadata.get("page_end")
    if page_start is not None and page_end is not None:
        label_parts.append(f"Page {page_start}" if page_start == page_end else f"Pages {page_start}-{page_end}")

    return ", ".join(label_parts) if label_parts else "Unknown source"
