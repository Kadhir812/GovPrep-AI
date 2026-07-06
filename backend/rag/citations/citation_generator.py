from domain.entities.scored_chunk import ScoredChunk
from domain.entities.source_citation import SourceCitation
from domain.interfaces.citation_generator import ICitationGenerator

_UNKNOWN_DOCUMENT = "Unknown document"
_UNKNOWN_PAGE = "Unknown page"


class CitationGenerator(ICitationGenerator):
    """Deterministic, non-LLM mapping from retrieved chunks to citation
    records - one per chunk, always, regardless of which sources an LLM
    chooses to mention in its own answer (see answer-generator.md's
    citations_used, a model self-report of usage, not a substitute for a
    complete citation trail). Calling this on the exact chunk list that fed
    the prompt is what "attach citations to every answer" means in practice:
    the citation list never depends on the model cooperating."""

    def generate(
        self, chunks: list[ScoredChunk], document_names: dict[str, str] | None = None
    ) -> list[SourceCitation]:
        names = document_names or {}
        return [self._build_citation(chunk, names) for chunk in chunks]

    def _build_citation(self, chunk: ScoredChunk, document_names: dict[str, str]) -> SourceCitation:
        document_id = chunk.metadata.get("document_id")
        document_name = document_names.get(str(document_id)) if document_id else None

        section_value = chunk.metadata.get("section") or chunk.metadata.get("heading") or chunk.metadata.get("unit")

        return SourceCitation(
            chunk_id=chunk.chunk_id,
            document_name=document_name or _UNKNOWN_DOCUMENT,
            section=str(section_value) if section_value else None,
            page=_format_page(chunk.metadata.get("page_start"), chunk.metadata.get("page_end")),
        )


def _format_page(page_start: object, page_end: object) -> str:
    if page_start is None or page_end is None:
        return _UNKNOWN_PAGE
    return f"Page {page_start}" if page_start == page_end else f"Pages {page_start}-{page_end}"
