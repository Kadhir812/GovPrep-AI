from dataclasses import dataclass, replace

from domain.entities.chunk import Chunk
from domain.entities.parsed_document import ParsedDocument
from domain.entities.structured_document import DocumentSection
from domain.interfaces.chunker import IChunker
from domain.interfaces.document_structurer import IDocumentStructurer
from rag.chunking.section_chunker import split_section_text
from rag.chunking.token_estimator import estimate_tokens
from rag.structuring.document_structurer import DocumentStructurer

DEFAULT_TARGET_TOKENS = 400
DEFAULT_OVERLAP_TOKENS = 60
DEFAULT_MAX_TOKENS = 512
DEFAULT_MIN_TOKENS = 120


@dataclass(frozen=True, slots=True)
class _ChunkPiece:
    text: str
    section: DocumentSection


class RecursiveChunker(IChunker):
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

        pieces: list[_ChunkPiece] = []
        for section in structured.sections:
            section_pieces = split_section_text(
                section.text,
                target_tokens=self._target_tokens,
                overlap_tokens=self._overlap_tokens,
                max_tokens=self._max_tokens,
                min_tokens=self._min_tokens,
            )
            for piece in section_pieces:
                pieces.append(_ChunkPiece(text=piece, section=section))

        coalesced_pieces = self._coalesce_adjacent_pieces(pieces)

        chunks: list[Chunk] = []
        index = 0
        for piece in coalesced_pieces:
            chunks.append(self._build_chunk(index, piece.text, piece.section))
            index += 1
        return chunks

    def _coalesce_adjacent_pieces(self, pieces: list[_ChunkPiece]) -> list[_ChunkPiece]:
        if not pieces:
            return []

        coalesced: list[_ChunkPiece] = []
        buffer = pieces[0]
        for piece in pieces[1:]:
            if self._should_merge(buffer, piece):
                buffer = self._merge_pieces(buffer, piece)
                continue
            coalesced.append(buffer)
            buffer = piece
        coalesced.append(buffer)

        merged_tail: list[_ChunkPiece] = []
        for piece in coalesced:
            if (
                merged_tail
                and estimate_tokens(piece.text) < self._min_tokens
                and self._can_fit(merged_tail[-1], piece)
            ):
                merged_tail[-1] = self._merge_pieces(merged_tail[-1], piece)
            else:
                merged_tail.append(piece)

        return merged_tail

    def _should_merge(self, left: _ChunkPiece, right: _ChunkPiece) -> bool:
        left_tokens = estimate_tokens(left.text)
        right_tokens = estimate_tokens(right.text)
        if left_tokens >= self._target_tokens and right_tokens >= self._min_tokens:
            return False
        return self._can_fit(left, right)

    def _can_fit(self, left: _ChunkPiece, right: _ChunkPiece) -> bool:
        return estimate_tokens(self._join_piece_text(left.text, right.text)) <= self._max_tokens

    def _merge_pieces(self, left: _ChunkPiece, right: _ChunkPiece) -> _ChunkPiece:
        text = self._join_piece_text(left.text, right.text)
        section = left.section
        if not section.heading_path and right.section.heading_path:
            section = right.section
        return _ChunkPiece(
            text=text,
            section=replace(
                section,
                text=text,
                page_start=min(left.section.page_start, right.section.page_start),
                page_end=max(left.section.page_end, right.section.page_end),
            ),
        )

    @staticmethod
    def _join_piece_text(left: str, right: str) -> str:
        return f"{left.strip()}\n\n{right.strip()}".strip()

    def _build_chunk(self, index: int, text: str, section: DocumentSection) -> Chunk:
        heading_path = section.heading_path
        unit = heading_path[0].title if len(heading_path) >= 1 else None
        section_title = heading_path[1].title if len(heading_path) >= 2 else None
        heading = heading_path[-1].title if heading_path else None
        return Chunk(
            index=index,
            text=text,
            embed_text=text,
            unit=unit,
            section=section_title,
            heading=heading,
            heading_path=tuple(h.title for h in heading_path),
            content_type=section.content_type,
            page_start=section.page_start,
            page_end=section.page_end,
            token_count=estimate_tokens(text),
        )
