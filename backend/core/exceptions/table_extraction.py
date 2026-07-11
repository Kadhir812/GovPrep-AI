class TableExtractionError(Exception):
    """A table extractor backend could not run at all (library missing,
    document unreadable) or failed wholesale. Callers treat this as "try the
    next extractor" - it must never propagate out of table ingestion, since
    table extraction failures must never fail document ingestion."""
