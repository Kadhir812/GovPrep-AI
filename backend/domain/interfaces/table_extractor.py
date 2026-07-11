from abc import ABC, abstractmethod

from domain.entities.extracted_table import ExtractedTable


class ITableExtractor(ABC):
    """One table-extraction backend (Docling, Camelot, ...). Implementations
    are tried in priority order by TableExtractionService - each gets only
    the pages a cheaper detector flagged and earlier extractors didn't cover.
    Raise core.exceptions.table_extraction.TableExtractionError when the
    backend cannot run (library not installed, unreadable document); return
    an empty list when it ran but found nothing. New extractors are added by
    implementing this interface and inserting into the chain - nothing else
    changes."""

    @property
    @abstractmethod
    def name(self) -> str: ...

    @abstractmethod
    def extract(self, content: bytes, pages: set[int]) -> list[ExtractedTable]:
        """Extract tables found on the given 1-based pages of a PDF."""
