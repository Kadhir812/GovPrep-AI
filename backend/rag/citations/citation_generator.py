import re

from domain.entities.scored_chunk import ScoredChunk
from domain.entities.source_citation import SourceCitation
from domain.interfaces.citation_generator import ICitationGenerator

_UNKNOWN_DOCUMENT = "Unknown document"
_UNKNOWN_PAGE = "Unknown page"

# "unit"/"section" chunk metadata comes from two different writers that
# disagree on shape: contextual_embedding.py's build_chunk_metadata() (used
# by the offline retrieval-eval scripts) normalizes to lowercase,
# underscore-joined ("unit_2_political_theory"); the LIVE ingestion pipeline
# (DocumentIngestionPipeline._build_vector_metadata) stores chunk.unit/
# chunk.section RAW, verbatim, with original spacing and casing ("UNIT 2
# State", "2.2 Essential Elements of State") - confirmed against a real
# uploaded textbook's stored Chroma metadata. Splitting on whitespace *and*
# underscore, and matching the label token case-insensitively, extracts the
# identifier ("2", "2.2") correctly from either shape without caring which
# writer produced it.
_LABEL_TOKENS = frozenset({"unit", "section"})
_IDENTIFIER_PATTERN = re.compile(r"^\d+(\.\d+)*$")
_TOKEN_SPLIT_PATTERN = re.compile(r"[\s_]+")


def _tokenize(value: str) -> list[str]:
    return [token for token in _TOKEN_SPLIT_PATTERN.split(value.strip()) if token]


def _extract_identifier(value: str) -> str | None:
    for token in _tokenize(value):
        if token.lower() in _LABEL_TOKENS:
            continue
        return token if _IDENTIFIER_PATTERN.match(token) else None
    return None


def _humanize(value: str) -> str:
    """Best-effort fallback when no clean identifier can be extracted -
    title-cases each word rather than showing a raw underscore-joined string
    or (for already-raw input) just passing mixed-up casing through."""
    return " ".join(word.capitalize() for word in _tokenize(value))


def _format_unit(unit_metadata: object) -> str | None:
    if not unit_metadata:
        return None
    value = str(unit_metadata)
    identifier = _extract_identifier(value)
    return f"Unit {identifier}" if identifier else _humanize(value)


def _format_section(section_metadata: object, heading_metadata: object) -> str | None:
    if section_metadata:
        value = str(section_metadata)
        identifier = _extract_identifier(value)
        return f"Section {identifier}" if identifier else _humanize(value)
    # `heading` is always stored raw by both writers, so it's already
    # presentable as-is.
    return str(heading_metadata) if heading_metadata else None


def _format_page(page_start: object, page_end: object) -> str:
    if page_start is None or page_end is None:
        return _UNKNOWN_PAGE
    return f"Page {page_start}" if page_start == page_end else f"Pages {page_start}-{page_end}"


class CitationGenerator(ICitationGenerator):
    """Deterministic, non-LLM mapping from retrieved chunks to citation
    records - one per chunk, always, regardless of which sources an LLM
    chooses to mention in its own answer (see answer-generator.md's
    citations_used, a model self-report of usage, not a substitute for a
    complete citation trail). Calling this on the exact chunk list that fed
    the prompt is what "attach citations to every answer" means in practice:
    the citation list never depends on the model cooperating.

    Each citation displays as a Book -> Unit -> Section -> Pages hierarchy,
    built entirely from metadata each chunk already carries (document_id,
    unit, section, heading, page_start/page_end) - no new metadata field, no
    retrieval or answer-generation change."""

    def generate(
        self, chunks: list[ScoredChunk], document_names: dict[str, str] | None = None
    ) -> list[SourceCitation]:
        names = document_names or {}
        return [self._build_citation(chunk, names) for chunk in chunks]

    def _build_citation(self, chunk: ScoredChunk, document_names: dict[str, str]) -> SourceCitation:
        document_id = chunk.metadata.get("document_id")
        document_name = document_names.get(str(document_id)) if document_id else None

        return SourceCitation(
            chunk_id=chunk.chunk_id,
            document_name=document_name or _UNKNOWN_DOCUMENT,
            unit=_format_unit(chunk.metadata.get("unit")),
            section=_format_section(chunk.metadata.get("section"), chunk.metadata.get("heading")),
            page=_format_page(chunk.metadata.get("page_start"), chunk.metadata.get("page_end")),
        )
