# Knowledge Base - Document Chunking

Splits an already-parsed document into token-bounded chunks using logical document sections, not raw physical pages. Chunking still has no database access and does not call any embedding API.

## Layers

| Layer | Path | Responsibility |
|---|---|---|
| Domain entity | `backend/domain/entities/chunk.py` | `Chunk` dataclass with display text, embedding text, structural metadata, page range, and token estimate |
| Domain interface | `backend/domain/interfaces/chunker.py` | `IChunker` - `chunk(document: ParsedDocument) -> list[Chunk]` |
| Structuring input | `backend/rag/structuring/document_structurer.py` | Builds semantic `DocumentSection` objects from parsed pages before splitting |
| Token estimate | `backend/rag/chunking/token_estimator.py` | Dependency-free `estimate_tokens` / `tokens_to_chars` helpers, using roughly 4 chars per token |
| Split wrapper | `backend/rag/chunking/section_chunker.py` | Keeps small sections whole, wraps `split_text`, then coalesces tiny trailing pieces |
| Splitting algorithm | `backend/rag/chunking/text_splitter.py` | Existing recursive character/sentence/paragraph splitter with overlap |
| Chunker | `backend/rag/chunking/recursive_chunker.py` | `RecursiveChunker` - structures first, splits each section, attaches metadata, assigns chunk index |

Input is a `ParsedDocument` from [`rag/parsing`](document-parsing.md). `RecursiveChunker.chunk()` keeps the public `IChunker` signature unchanged, but internally it now runs the document through [`document structuring`](document-structuring.md) before splitting text.

## Usage

```python
from rag.chunking.recursive_chunker import RecursiveChunker

chunker = RecursiveChunker(
    target_tokens=400,
    overlap_tokens=60,
    max_tokens=512,
    min_tokens=120,
)
chunks = chunker.chunk(parsed_document)

for c in chunks:
    c.index          # 0-based, sequential across the whole document
    c.text           # original chunk text returned to users
    c.embed_text     # embedding input; initially same as text until contextual embedding is applied
    c.unit           # first heading in the section path, if present
    c.section        # second heading in the section path, if present
    c.heading        # deepest heading in the section path, if present
    c.heading_path   # tuple[str, ...] with the full semantic heading path
    c.content_type   # concept / exercise / glossary / front_matter
    c.page_start     # first physical page covered by the logical section
    c.page_end       # last physical page covered by the logical section
    c.token_count    # estimated tokens for c.text
```

`RecursiveChunker.__init__` raises `ValueError` if token budgets are invalid: `target_tokens` must be positive, `max_tokens >= target_tokens`, `overlap_tokens` must be non-negative and smaller than `target_tokens`, and `min_tokens` must be non-negative and smaller than `target_tokens`.

## Section-first splitting

The chunker first converts parsed pages into `StructuredDocument.sections`. Each `DocumentSection` is bounded by the heading hierarchy, carries its full heading path, and can span multiple physical pages. The chunker then splits only within that section's text. This means chunks do not cross Unit/Section boundaries, but a concept that continues across a PDF page break can stay together before token splitting happens.

Heading lines themselves are carried as metadata instead of being included as standalone section text, so heading-only chunks are avoided by construction.

## Token-aware behavior

`section_chunker.split_section_text()` estimates tokens using `estimate_tokens()` and converts token budgets back to character budgets for the existing `split_text()` function. The splitter itself remains dependency-free and unchanged.

Sections at or under `max_tokens` are kept whole. Larger sections are split near the target budget with overlap, then small pieces are coalesced when possible so the pipeline avoids weak tiny tail chunks.

Coalescing happens in two passes:

- `section_chunker.split_section_text()` coalesces pieces produced while splitting one logical section.
- `RecursiveChunker._coalesce_adjacent_pieces()` then coalesces adjacent pieces across the whole document when they still fit under `max_tokens`. This catches tiny sections created by heuristic heading boundaries, such as table/glossary fragments, without changing the parser or structurer.

The default budgets are:

| Setting | Default | Purpose |
|---|---:|---|
| `target_tokens` | `400` | Preferred chunk size |
| `overlap_tokens` | `60` | Context carried between split pieces |
| `max_tokens` | `512` | Hard cap target checked by the section wrapper |
| `min_tokens` | `120` | Coalescing threshold for small pieces |

## Metadata propagation

Every chunk gets structural metadata from its source `DocumentSection`:

| Chunk field | Source |
|---|---|
| `unit` | First heading in `heading_path`, usually `UNIT n ...` |
| `section` | Second heading in `heading_path`, usually `n.n ...` |
| `heading` | Deepest heading in the section path |
| `heading_path` | Full heading path as plain strings |
| `content_type` | Keyword classification from the deepest heading |
| `page_start` / `page_end` | Physical page range covered by the logical section |
| `token_count` | Estimated tokens in `Chunk.text` |

`embed_text` is initialized to the same value as `text`. The embedding stage can later replace it with contextualized input while leaving `text` untouched.

## Current retrieval-eval artifact

Latest tested chunk artifact for the Class 11 Political Science textbook:

```text
backend/tmp/retrieval_eval/class_11_political_science_english_2024_current/chunks.jsonl
backend/tmp/retrieval_eval/class_11_political_science_english_2024_current/summary.json
```

Generated from:

```powershell
.\venv\Scripts\python.exe backend\scripts\retrieval_eval\build_book_index.py --pdf "C:\Users\Dell\Downloads\Class_11_Political_Science_English_2024_Edition-www.tntextbooks.in_compressed_removed.pdf" --out backend\tmp\retrieval_eval\class_11_political_science_english_2024_current
```

Current summary:

| Metric | Value |
|---|---:|
| Pages | `312` |
| Chunks | `526` |
| Min estimated tokens | `82` |
| Max estimated tokens | `512` |
| Average estimated tokens | `364.53` |
| Content types | `495 concept`, `27 exercise`, `4 glossary` |

Older folders such as `class_11_political_science_english_2024`,
`class_11_political_science_english_2024_after_heading_fix`, and
`class_11_political_science_english_2024_after_fallback_filter` are stale evaluation artifacts.
They still show earlier issues such as `min token_count = 1`, lower average chunk size, and polluted
heading metadata. Use the `_current` folder when checking the latest tested output.

## Retrieval smoke test

A local lexical smoke test over `chunks.jsonl` was run with five representative questions. This is
not a substitute for embedding/vector retrieval, but it verifies that chunk boundaries and structural
metadata keep answer context discoverable.

| Question | Result |
|---|---|
| What is liberalism and what are its major phases? | Relevant `8.1 Liberalism` chunks were retrieved, though a broader ideology chunk ranked first. |
| What are the essential elements of a State? | Top chunks came from `2.2 Essential Elements of State` on pages `22-25`. |
| What are the functions of political parties? | The exact `10.4 Functions of Political Parties` section was retrieved, but ranked below nearby political-party content. |
| What is distributive justice? | Top chunks came from the equality section on pages `37-38`. |
| What are the powers or functions of the Election Commission of India? | Top chunks came from `11.4 Election Commission of India` on pages `213-221`. |

The smoke test passed for basic answerability. Remaining retrieval-quality caveat: a few noisy
heuristic headings still exist (for example `GREAT THINKERS > Introduction` and `N > Democracy`).
They do not recreate the old tiny-chunk problem, but real vector retrieval should be checked before
treating ranking quality as final.

## Known gaps / next steps

- Now called from [the ingestion pipeline](ingestion-pipeline.md), which persists each resulting
  `Chunk` via `IChunkRepository` (see [metadata-storage.md](metadata-storage.md)). Contextual
  embedding (`apply_contextual_embedding`) is still not applied in that pipeline — see
  [ingestion-pipeline.md](ingestion-pipeline.md#known-gaps--next-steps).
- Token counts are estimates, not tokenizer-exact counts. This keeps the module dependency-free, but exact model tokenization would require a tokenizer dependency.
- Heading detection is still heuristic and text-stream based; unusual textbooks may need a custom `HeadingRule` list passed to `DocumentStructurer`.
