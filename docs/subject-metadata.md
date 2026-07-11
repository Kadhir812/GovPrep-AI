# Knowledge Base — Subject Metadata at Ingestion

Every ingested chunk now carries a non-empty `subject` field ("history", "political science",
"indian polity", ...) in its Chroma metadata. Single-subject books get the subject from their
filename; Classes 6–10 Social Science books (which bundle History, Geography, Civics, and
Economics into one volume) get per-section subjects from deterministic divider-page detection —
no PDF splitting, no LLM. Retrieval logic is unchanged: BM25's corpus metadata is read back from
Chroma via `IVectorIndex.get_all()`, so both engines see the same `subject` automatically, and
`MetadataFilter` can already scope on it (`equals={"subject": "history"}`) the day something
builds that filter.

## Layers

| Layer | Path | Responsibility |
|---|---|---|
| Rules | `backend/rag/structuring/subject_rules.py` | `infer_book_subject(filename)` (book identification), `assign_section_subjects(sections, filename)` (per-section tagging) — the only new module |
| Entities | `domain/entities/structured_document.py`, `domain/entities/chunk.py` | `DocumentSection.subject: str = ""`, `Chunk.subject: str = ""` (defaults keep every existing constructor working) |
| Wiring | `backend/rag/structuring/document_structurer.py` | `structure()` calls `assign_section_subjects()` after section building — subject flows to chunks with zero pipeline changes |
| Propagation | `backend/rag/chunking/recursive_chunker.py` | `_build_chunk()` copies `section.subject` onto each chunk |
| Storage | `backend/services/knowledge_base/ingestion_pipeline.py` | `_build_vector_metadata()` emits `"subject": chunk.subject or "general"` |

## Book identification (filename → subject profile)

Deterministic substring rules over a separator-normalized, lowercased filename; first hit wins:

| Filename contains | Subject | Multi-subject? |
|---|---|---|
| `social science` | `social science` (default until first divider) | **yes** — divider detection runs |
| `political science` | `political science` | no |
| `polity` | `indian polity` | no |
| `history` / `geography` / `civics` / `economics` | that subject | no |
| anything else | `general` | no |

`"social science"` is checked first so a Social Science volume can never fall into a
single-subject rule. The original upload filename reaches the structurer via
`ParsedDocument.metadata.filename` (the pipeline passes `document.filename` to the parser — disk
files are named by UUID, but that name is never used for inference).

## Divider detection (multi-subject books only)

A divider is a bare subject name alone on its line (`HISTORY`, case-insensitive, optional
trailing colon). The heading rules deliberately have no ALL-CAPS heuristic
([document-structuring.md](document-structuring.md)), so divider lines always survive as plain
section *text* — detection happens post-structuring over final sections. Two guards separate real
dividers from other standalone subject-name lines, both scoped to a single section so a real
divider can never be suppressed by text elsewhere:

| Guard | Rule | Catches |
|---|---|---|
| TOC context | ≥2 of the 5 non-empty lines after the banner end in a digit (contents entries' page numbers) | the TOC's subject group headers |
| Listing cluster | a *distinct* subject's banner within 3,000 chars in the same section | contents without page numbers, "branches of social science" enumerations |

Surviving banners become boundaries at their absolute text offset. A section belongs to the last
boundary at or before its own start: a divider *opening* a section covers that section; a divider
in a section's tail (the usual case — the banner line lands after the previous subject's last
content) applies from the next section onward. Sections before the first divider (title pages,
TOC, preface) keep `social science`.

## Non-empty guarantee

`assign_section_subjects()` always assigns (`general` for unrecognized books, the book default
when no divider survives), and `_build_vector_metadata()` has a final `or "general"` fallback for
any `Chunk` built outside the real structuring path. Regression-tested end-to-end.

## Verified behavior

- 19 unit tests (`tests/unit/rag/structuring/`): filename inference for all four book families +
  unknown; divider ordering; divider-opens-section; TOC guard (without it, the TOC's last banner
  would mislabel everything until the first real divider); listing-cluster guard; prose mentions
  not boundaries; case-insensitivity; no-divider fallback; single-subject stamping; the non-empty
  guarantee across every family; full ParsedDocument → chunks → vector-metadata propagation.
- Real-PDF check: the 14-page Indian Polity excerpt parses and chunks with every chunk tagged
  `indian polity`.

## Divider matching is uppercase-strict (hardened 2026-07-11)

`_BANNER_PATTERN` requires the divider line to be **exactly** one of `HISTORY`/`GEOGRAPHY`/
`CIVICS`/`ECONOMICS` in ALL CAPS (optional trailing colon) - case-sensitive, not merely
whole-line. Real Samacheer divider pages are consistently rendered in caps; ordinary content
that echoes a subject word standalone on its own line is consistently Title Case (`History` on
an exercise page, `Geography` inside a wrapped unit title - both observed on the real Std 10
book). Before this change those Title Case lines would also have matched (case-insensitive) and
happened to be harmless no-ops on Std 10 only because each sat inside its own subject's
territory; a Title Case echo of a *different* subject elsewhere would have silently mislabeled
everything after it. Re-running the real Std 10 PDF through the tightened rule (offline, no
re-ingestion) produced **identical page bands and chunk counts** to what's already stored -
zero behavioral change for that book, purely defensive for future uploads.

## Known gaps

- ~~No real Classes 6–10 book has been ingested yet~~ — **validated on a real book 2026-07-11**:
  Std 10 Social Science (2025 edition, 337 pages, 746 chunks) detected all four dividers with
  zero rule tweaks. Clean contiguous subject bands in canonical order — history pp. 1–127
  (285 chunks), geography 130–238 (227), civics 240–291 (123), economics 293–337 (111) — no
  false TOC boundaries, content spot-checks per discipline correct ("Outbreak of World War I" →
  history, "India – Location, Relief and Drainage" → geography, "Indian Constitution" → civics,
  "Gross Domestic Product" → economics). Each discipline restarts its own "UNIT 1", which subject
  metadata now disambiguates. Remaining untested: other grades' editions (Std 6–9) — same series,
  so expected to behave identically, but verify per-subject counts on first upload of each.
- ~~Existing ingested books have no `subject` field~~ — backfilled 2026-07-10 via
  `scripts/backfill_subject_metadata.py` (metadata-only, works for single-subject books;
  multi-subject books still need real re-ingestion for divider detection). All 2,865 chunks
  verified tagged. Restart the API server after any backfill — the count-keyed BM25/subject-
  catalog caches can't see a pure metadata update.
- ~~Nothing filters on `subject` yet~~ — subject filtering shipped: `GET /study/subjects`
  catalog + Study page subject dropdown + `subjects` request field, merged into `MetadataFilter`
  as `is_in={"subject": (...)}` ([metadata-filtering.md](metadata-filtering.md)).
- The Postgres `chunks` table has no `subject` column — the field lives in Chroma metadata (and
  on the `Chunk` entity in memory) only; adding a column needs an Alembic migration.
