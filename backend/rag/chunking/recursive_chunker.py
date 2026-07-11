from domain.entities.chunk import Chunk
from domain.entities.parsed_document import ParsedDocument
from domain.entities.structured_document import DocumentSection, PageBounds
from domain.interfaces.chunker import IChunker
from domain.interfaces.document_structurer import IDocumentStructurer
from rag.chunking.section_chunker import split_section_text
from rag.chunking.token_estimator import estimate_tokens
from rag.structuring.document_structurer import DocumentStructurer, page_for_offset

DEFAULT_TARGET_TOKENS = 400
DEFAULT_OVERLAP_TOKENS = 60
DEFAULT_MAX_TOKENS = 512
DEFAULT_MIN_TOKENS = 120


class RecursiveChunker(IChunker):
    """Section-first chunking with sections as hard semantic boundaries.

    Every detected heading owns exactly one concept in an educational
    textbook, so a chunk never mixes text from two sections: an oversized
    section is split (with overlap) and its sub-minimum tail pieces coalesce
    only within that section, while a section smaller than min_tokens stays a
    standalone chunk rather than being merged into a neighbouring concept.
    Retrieval precision is deliberately preferred over the minimum token
    budget. Every chunk carries its own section's unit/heading/content_type,
    but page_start/page_end are resolved from the chunk's own text position -
    not copied wholesale from the section - so a chunk drawn from the tail of
    a multi-page section cites the pages it actually occupies, not the whole
    section's span."""

    def __init__(
        self,
        target_tokens: int = DEFAULT_TARGET_TOKENS,
        overlap_tokens: int = DEFAULT_OVERLAP_TOKENS,
        max_tokens: int = DEFAULT_MAX_TOKENS,
        min_tokens: int = DEFAULT_MIN_TOKENS,
        structurer: IDocumentStructurer | None = None,
    ) -> None:
        if target_tokens <= 0:
            raise ValueError("target_tokens must be positive")
        if max_tokens < target_tokens:
            raise ValueError("max_tokens must be greater than or equal to target_tokens")
        if overlap_tokens < 0 or overlap_tokens >= target_tokens:
            raise ValueError("overlap_tokens must be non-negative and smaller than target_tokens")
        if min_tokens < 0 or min_tokens >= target_tokens:
            raise ValueError("min_tokens must be non-negative and smaller than target_tokens")
        self._target_tokens = target_tokens
        self._overlap_tokens = overlap_tokens
        self._max_tokens = max_tokens
        self._min_tokens = min_tokens
        self._structurer = structurer or DocumentStructurer()

    def chunk(self, document: ParsedDocument) -> list[Chunk]:
        structured = self._structurer.structure(document)

        chunks: list[Chunk] = []
        for section in structured.sections:
            for piece_text, local_start, local_end in split_section_text(
                section.text,
                target_tokens=self._target_tokens,
                overlap_tokens=self._overlap_tokens,
                max_tokens=self._max_tokens,
                min_tokens=self._min_tokens,
            ):
                chunks.append(
                    self._build_chunk(
                        len(chunks), piece_text, local_start, local_end, section, structured.page_bounds
                    )
                )
        return chunks

    def _build_chunk(
        self,
        index: int,
        text: str,
        local_start: int,
        local_end: int,
        section: DocumentSection,
        page_bounds: tuple[PageBounds, ...],
    ) -> Chunk:
        heading_path = section.heading_path
        unit = heading_path[0].title if len(heading_path) >= 1 else None
        section_title = heading_path[1].title if len(heading_path) >= 2 else None
        heading = heading_path[-1].title if heading_path else None
        abs_start = section.abs_start + local_start
        abs_end_exclusive = section.abs_start + local_end
        page_start = page_for_offset(abs_start, page_bounds)
        page_end = page_for_offset(max(abs_start, abs_end_exclusive - 1), page_bounds)
        return Chunk(
            index=index,
            text=text,
            embed_text=text,
            unit=unit,
            section=section_title,
            heading=heading,
            heading_path=tuple(h.title for h in heading_path),
            content_type=section.content_type,
            page_start=page_start,
            page_end=max(page_start, page_end),
            token_count=estimate_tokens(text),
            subject=section.subject,
        )
