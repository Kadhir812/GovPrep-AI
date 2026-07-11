# Knowledge Base — Citation Generator

Deterministically maps retrieved chunks to citation records — document name, page, section, and
chunk id — with no LLM involved. Where [prompt-builder.md](prompt-builder.md)'s `Citation` and
[answer-generator.md](answer-generator.md)'s `citations_used` describe which markers an LLM
*chose* to reference inline, this module produces a complete, model-independent citation record
for every chunk that was retrieved.

## Layers

| Layer | Path | Responsibility |
|---|---|---|
| Domain entity | `backend/domain/entities/source_citation.py` | `SourceCitation` — `chunk_id`, `document_name`, `unit`, `section`, `page` |
| Domain interface | `backend/domain/interfaces/citation_generator.py` | `ICitationGenerator` — `generate(chunks, document_names) -> list[SourceCitation]` |
| Generator | `backend/rag/citations/citation_generator.py` | `CitationGenerator` |

Input is `list[ScoredChunk]` — the same retrieved/reranked chunks that fed
[prompt-builder.md](prompt-builder.md). Output is `list[SourceCitation]`, one per input chunk,
always, in the same order.

## Usage

```python
from rag.citations.citation_generator import CitationGenerator

generator = CitationGenerator()
citations = generator.generate(
    retrieved_chunks,
    document_names={"3f2a...": "Class 11 Political Science"},  # document_id -> human title
)

for c in citations:
    c.chunk_id        # "308d17f1-..."
    c.document_name   # "Class 11 Political Science" (or "Unknown document" if not resolvable)
    c.unit            # "Unit 2" (extracted identifier; None if unit metadata is missing)
    c.section         # "Section 2.2" (falls back to raw heading text if section is missing; None if neither present)
    c.page            # "Pages 100-102" or "Page 103" (or "Unknown page" if page fields are missing)
```

`unit`/`section` display as a clean `Book -> Unit -> Section -> Pages` hierarchy (e.g. `Political
Science`, `Unit 2`, `Section 2.2`, `Pages 21-23`) rather than the raw metadata value — see
"Book → Unit → Section → Pages hierarchy" below.

## Why `document_names` is a plain dict, not a repository dependency

A chunk's stored metadata (see
`DocumentIngestionPipeline._build_vector_metadata`, [ingestion-pipeline.md](ingestion-pipeline.md))
only carries `document_id` (a UUID) — there is no human-readable document title inside Chroma
metadata. Resolving that title means a Postgres lookup (`IDocumentRepository.get_by_id`), but
every `rag/` module in this codebase is deliberately dependency-free / has no database access (see
[document-parsing.md](document-parsing.md), [document-chunking.md](document-chunking.md), etc.).
Rather than break that pattern, `CitationGenerator` takes an already-resolved `document_id ->
title` mapping as plain data. The caller (a future orchestrating service, not yet built) is
responsible for querying `IDocumentRepository` once for the small number of unique document ids
in a result set and building that dict — `CitationGenerator` itself stays a pure, fully
unit-testable function with no I/O.

## Graceful degradation

Every field degrades independently rather than raising, since a citation is best-effort display
text, not a validated contract (same philosophy as
[prompt-builder.md](prompt-builder.md#citation-labels)):

| Situation | Result |
|---|---|
| `document_id` missing from `document_names` (or chunk has no `document_id` at all) | `document_name = "Unknown document"` |
| No `document_names` argument passed at all | Every citation gets `"Unknown document"` |
| `unit` metadata empty/missing | `unit = None` |
| `section` metadata empty/missing | Falls back to raw `heading` text; `None` if that's missing too (no longer falls back to `unit` — `unit` is its own field now, so folding it into `section` too would show the same value twice) |
| `unit`/`section` metadata present but no clean identifier can be extracted (e.g. doesn't start with a number) | Humanized fallback (underscores → spaces, each word capitalized) instead of raising or showing raw text |
| `page_start`/`page_end` missing | `page = "Unknown page"` |
| Empty `chunks` list | `[]` |

## Book → Unit → Section → Pages hierarchy

`unit`/`section` chunk metadata is stored **normalized** (lowercase, underscore-joined — see
`build_chunk_metadata()` in [embedding-service.md](embedding-service.md#chunk-metadata)), e.g.
`"unit_2_political_theory"` or `"2.2_essential_elements_of_state"`. Previously this raw normalized
string went straight into the citation. `_extract_identifier()` now pulls just the leading
number/dotted-number (`"2"`, `"2.2"`) out of that string, skipping a literal `"unit"`/`"section"`
label token if the metadata included one, and renders `f"Unit {identifier}"` /
`f"Section {identifier}"`. `heading` is stored **raw** (not normalized), so a `section` fallback to
it is used as-is. If no clean identifier can be extracted (e.g. an unusual heading shape),
`_humanize()` turns the underscore-joined value back into readable words rather than showing raw
underscores or raising — same "best-effort display text" philosophy as everything else in this
module. No new metadata field was needed for any of this; `unit` on `SourceCitation` is populated
entirely from the existing `unit` chunk metadata.

## "Attach citations to every answer"

`CitationGenerator.generate()` maps over its entire input unconditionally — every retrieved chunk
produces exactly one `SourceCitation`, with no filtering or dropping. Calling it on the *same*
chunk list that was handed to `PromptBuilder`/`OpenAIAnswerGenerator` is what makes "attach
citations to every answer" true in practice: unlike `GeneratedAnswer.citations` (a subset the LLM
self-reports as "used"), this citation list never depends on the model cooperating or getting the
citation markers right.

## Dependencies

None beyond the standard library — no new dependency, consistent with
[query-processing.md](query-processing.md) and [document-chunking.md](document-chunking.md).

## Known gaps / next steps

- Not wired into any pipeline or route yet — a caller today has to resolve `document_names`
  itself and call this generator manually alongside `PromptBuilder`/`OpenAIAnswerGenerator`.
- No combined "answer + citations" response type — pairing a `GeneratedAnswer` with
  `list[SourceCitation]` into one API-facing response shape is left to a future API layer.
- `page` is a pre-formatted display string (`"Pages 100-102"`), not raw `page_start`/`page_end`
  integers — matches how [prompt-builder.md](prompt-builder.md)'s citation labels already format
  pages, but a caller wanting the raw numbers for further processing would need to re-parse it.
