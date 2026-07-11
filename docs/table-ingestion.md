# Knowledge Base — Table-Aware Ingestion

Tables in textbook PDFs are detected, extracted, and stored as **dedicated chunks**
(`content_type="table"`) that flow through the existing embedding, retrieval, filtering, and
citation stages unchanged. Extraction is deterministic (no LLM), additive (existing text chunks
are untouched), and failure-proof (a table-extraction failure can never fail an ingestion).

## Layers

| Layer | Path | Responsibility |
|---|---|---|
| Entity | `domain/entities/extracted_table.py` | `ExtractedTable` — header + rows + page range, representation-neutral |
| Interface | `domain/interfaces/table_extractor.py` | `ITableExtractor` — one backend; new extractors implement this and join the chain |
| Detector | `rag/parsing/tables/table_detector.py` | PyMuPDF geometric detection (lines strategy for bordered, guarded text strategy for borderless) — the cheap gate |
| Extractors | `rag/parsing/tables/docling_extractor.py`, `camelot_extractor.py` | Docling (primary; guarded import, converts only detected page ranges, flattens nested headers), Camelot (fallback; lattice→stream flavors) |
| Chain | `rag/parsing/tables/table_extraction_service.py` | detect → Docling → Camelot; usability guard drops malformed grids; never raises |
| Renderer | `rag/parsing/tables/table_renderer.py` | one `ExtractedTable` → markdown (stored `text`) + plain text (embedding body) |
| Chunk builder | `rag/chunking/table_chunk_builder.py` | table → `Chunk(content_type="table")` with subject/unit/section/heading inherited from the enclosing section (resolved by page) |
| Facade | `rag/parsing/tables/table_ingestion.py` | `build_table_chunks(content, parsed, start_index)` — the one call the pipeline makes; `build_default_table_ingestion()` for DI |
| Wiring | `services/knowledge_base/ingestion_pipeline.py`, `api/v1/dependencies/documents.py` | optional `table_ingestion` collaborator, PDF-only, run via `asyncio.to_thread`; toggle `TABLE_EXTRACTION_ENABLED` (default on) |

## Extraction chain

1. `TablePageDetector` flags candidate pages geometrically — no models, no new dependencies.
   Pages without tables never reach an extractor (the performance requirement).
2. **Docling** runs on exactly the flagged pages (contiguous ranges split into windows of at most
   16 pages per `convert()` call — `_MAX_PAGES_PER_CONVERSION`; converter reused). The cap exists
   because Docling holds a whole conversion's page bitmaps + model intermediates in memory at
   once: an uncapped run on the 942-page Indian Polity book grew until the uvicorn worker died
   with C++ `std::bad_alloc` mid-ingestion (observed live 2026-07-10; the capped retry peaked at
   ~2.6 GB and completed in ~41 min). Failures are isolated **per window** — one window crashing
   loses only that window's tables (its pages fall through to Camelot); only a total wipeout
   (every window failed) counts as extractor failure. Handles bordered/borderless tables, merged
   cells, nested headers (flattened to compound column names), multi-page tables (provenance page
   range). OCR is explicitly disabled
   (`PdfPipelineOptions(do_ocr=False, do_table_structure=True)`) — every target book is a
   born-digital PDF with a real text layer, so Docling's default `do_ocr=True` was running a full
   RapidOCR pass per candidate page that found nothing (confirmed on Class 12: identical 3 tables
   extracted with and without OCR, zero `RapidOCR returned empty result!` log lines once
   disabled). `do_table_structure` — the part that actually finds tables — stays on. A genuinely
   scanned book wouldn't reach Docling anyway, since `TablePageDetector`'s text-based detection
   (step 1) requires an existing text layer to find candidate pages in the first place.
3. Pages Docling produced no *usable* table for go to **Camelot** (lattice flavor first — needs
   Ghostscript; stream flavor as pure-Python fallback).
4. Pages still uncovered simply continue through the existing text pipeline unchanged.

Usable = ≥2 columns, ≥1 data row, ≥50% non-empty cells — malformed extractions (decorative boxes,
mis-detected prose) are dropped before they can become chunks. Missing libraries raise
`TableExtractionError`, which means "try the next extractor", never "fail ingestion"; the facade
catches everything else as a final guard.

## Two representations, one extraction

Both renderings come from the same `ExtractedTable`:

- **Markdown** → `chunk.text` (stored in Chroma, shown to the LLM in prompts). BM25's tokenizer
  (`[a-z0-9]+`) strips markdown syntax, so keyword search over the stored markdown sees exactly
  the cell words — no separate lexical copy needed.
- **Plain text** → `chunk.embed_text` (`"Article 14 – Equality"` pairs for 2-column tables,
  header-labeled cells for wider ones). `ContextualEmbedTextBuilder` wraps this — not the
  markdown grid — in the usual title/unit/section/page header for the dense embedding.

## What deliberately did NOT change

- **Retrieval stack** — hybrid retriever, BM25, reranker, citation generator: untouched. Table
  chunks enter Chroma like any chunk; BM25's corpus is read back from Chroma; citations format
  the same unit/section/page metadata.
- **Text chunking** — table chunks are *additive*. The raw table text PyMuPDF extracted stays in
  its paragraph chunks exactly as before (removing it would risk data loss when extraction
  fails); the structured table chunk is added alongside.
- **One necessary FilterBuilder rules change**: the intent-driven "concept" branch is now
  `is_in={"content_type": ("concept", "table")}` — without it, the concept filter (applied to
  most study queries) would have silently hidden every table chunk, violating retrieval parity.
  Glossary/exercise branches stay strict. The `MetadataFilter` mechanism itself is unchanged.

## Metadata

`_build_vector_metadata()` is unchanged — table chunks populate the same fields
(`document_id`, `subject`, `unit`, `section`, `heading`, `content_type`, `page_start`,
`page_end`, `token_count`), inherited from the section the table's first page falls in (last
covering section in reading order; falls back to last preceding section, then to the book-level
subject). Nothing is lost; citations and subject/book filtering work on table chunks unmodified.

## Verified behavior

- 22 unit tests (`tests/unit/rag/parsing/tables/`): renderer (markdown shape, pipe/newline
  cleaning, merged-cell padding, 2-col and n-col plain text), chain (detection gating, fallback
  only for uncovered pages, multi-page coverage, malformed-table dropping, extractor/detector
  crashes never propagate), chunk builder (full metadata propagation, book-subject fallback,
  vector metadata, contextual embed body, BM25 retrievability of cell words, citation output for
  a table chunk). Full backend suite passing: 307 tests.
- Real-PDF (Indian Polity excerpt, 14 pages): detector flags exactly 5 pages; **Docling extracts
  3 tables** (the Interim Government / First Cabinet member tables — rows, columns, and reading
  order verified against the source, correct chapter + `subject="indian polity"` + per-page
  citations); **Camelot's stream flavor recovers the remaining 2 pages** Docling produced nothing
  usable for — the full detect → primary → fallback chain exercised on real content. Two bugs
  found and fixed during this validation: a Windows temp-file `PermissionError` masking Camelot's
  results, and the PyPI `mcp` package (a docling transitive dependency) shadowing the project's
  local `backend/mcp` namespace package — fixed by making `backend/mcp` a regular package
  (`mcp/__init__.py`, see the comment there).
- **All three books fully validated (2026-07-10)**: Class 12 re-index → 621 chunks / **35
  tables**; Class 11 fresh upload → 657 chunks / **19 tables**; Indian Polity re-index → 2,063
  chunks / **422 tables** (Laxmikanth is by far the most table-dense; the count includes some
  noise — a few text blocks extracted as tables and placeholder `0`/`1` headers — acceptable
  under the additive design since text chunks are untouched). 100% subject-tagged, 100%
  fingerprinted, Postgres/Chroma counts in exact agreement, zero orphan vectors. Live user query
  ("Compare Lok Sabha and Rajya Sabha") answered with cross-book citations.
- **Full-book re-index (Class 12 Political Science, 311 pages)** via `POST
  /documents/{id}/reindex` (see [reindex.md](reindex.md)): 586 → 621 chunks, **35 table chunks**
  extracted, 100% subject-tagged, 100% `embed_text_hash`-fingerprinted. Spot-checked 3 of 35
  tables against the source PDF — rows/columns/reading order correct (one table's header row
  extracted as placeholder `0`/`1` column names rather than real labels; its data rows were still
  correct). Retrieval-layer check against the real production stack (query processing → intent →
  `FilterBuilder` → hybrid retrieval → rerank → citations, no LLM call): a COMPARE-intent question
  ("Compare Parliamentary and Presidential forms of government") retrieved the matching table
  chunk at rank #1 with a correct page/section citation; an EXPLAIN-intent question ("What are
  the sources of the Indian Constitution?") retrieved the matching table chunk at rank #3 (still
  correctly retrieved and cited, just outranked by two paragraph chunks) — expected, since table
  chunks currently get no reranking preference over paragraph chunks regardless of intent. If
  this becomes a real answer-quality problem, the agreed design (not yet built) is an
  intent-gated boost — e.g. COMPARE/Tabulate favor tables, EXPLAIN/DEFINE don't — never a blanket
  `content_type == "table"` bonus, since a blanket boost would wrongly promote tables even when
  prose is the better answer.

## Known gaps

- **Docling model download on first run** — the primary extractor fetches its layout models on
  first use; the first ingestion after deployment is slow. Pre-warm with any small PDF.
- **Camelot lattice flavor needs Ghostscript** installed on the host; without it only the stream
  flavor runs (borderless/digital PDFs still covered).
- **No Class 6–10 Social Science book in the corpus yet** — bordered/borderless/multi-page paths
  are regression-tested with fakes and validated on the Polity excerpt; validate against the real
  Samacheer books when they're uploaded (rows/columns/reading order vs. the source pages).
- **Existing ingested books have no table chunks** until re-ingested — table extraction runs at
  ingestion only.
- Raw table text still appears inside neighboring paragraph chunks (deliberate, see above) — a
  future de-duplication pass could subtract table bboxes from page text once extraction is
  trusted.
