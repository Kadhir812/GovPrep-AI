"""Facade the ingestion pipeline calls: PDF bytes + parsed document in,
ready-to-embed table chunks out. Composes TableExtractionService (detect ->
Docling -> Camelot) with TableChunkBuilder (section mapping + metadata).
Never raises - any unexpected failure is logged and yields zero table
chunks, leaving the document's existing text ingestion completely
untouched."""

import logging

from domain.entities.chunk import Chunk
from domain.entities.parsed_document import ParsedDocument
from rag.chunking.table_chunk_builder import TableChunkBuilder
from rag.parsing.tables.camelot_extractor import CamelotTableExtractor
from rag.parsing.tables.docling_extractor import DoclingTableExtractor
from rag.parsing.tables.table_detector import TablePageDetector
from rag.parsing.tables.table_extraction_service import TableExtractionService

_logger = logging.getLogger(__name__)


class TableIngestion:
    def __init__(self, extraction_service: TableExtractionService, chunk_builder: TableChunkBuilder) -> None:
        self._extraction_service = extraction_service
        self._chunk_builder = chunk_builder

    def build_table_chunks(self, content: bytes, document: ParsedDocument, start_index: int) -> list[Chunk]:
        try:
            tables = self._extraction_service.extract(content)
            if not tables:
                return []
            chunks = self._chunk_builder.build(document, tables, start_index)
            _logger.info(
                "table ingestion: %d table(s) -> %d chunk(s) for %s",
                len(tables),
                len(chunks),
                document.metadata.filename,
            )
            return chunks
        except Exception:
            # Belt-and-braces on top of TableExtractionService's own guards:
            # nothing table-related may ever fail the document's ingestion.
            _logger.exception("table ingestion failed for %s; continuing without table chunks",
                              document.metadata.filename)
            return []


def build_default_table_ingestion() -> TableIngestion:
    """Standard extractor chain: Docling (primary), Camelot (fallback).
    Future extractors are one more entry in this list."""
    return TableIngestion(
        extraction_service=TableExtractionService(
            detector=TablePageDetector(),
            extractors=[DoclingTableExtractor(), CamelotTableExtractor()],
        ),
        chunk_builder=TableChunkBuilder(),
    )
