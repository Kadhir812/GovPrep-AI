# Knowledge Base — Document Parsing

Extracts plain text from an already-uploaded file (PDF, TXT, or Markdown), preserving page
numbers and best-effort headings — no chunking, no database access, no embeddings.
The next semantic pipeline stage is [document structuring](document-structuring.md), which turns
parsed pages into logical sections before chunking.

## Layers

| Layer | Path | Responsibility |
|---|---|---|
| Domain entity | `backend/domain/entities/parsed_document.py` | `ParsedDocument`, `ParsedPage`, `DocumentMetadata` dataclasses |
| Domain interface | `backend/domain/interfaces/file_parser.py` | `IFileParser` — `parse(content, filename) -> ParsedDocument` |
| Parsers | `backend/rag/parsing/{pdf,txt,markdown}_parser.py` | `PdfParser`, `TxtParser`, `MarkdownParser` — one `IFileParser` implementation per file type |
| Text cleaning | `backend/rag/parsing/text_cleaning.py` | `clean_document_pages` (multi-page, PDF), `clean_page_text` (single-page, TXT/Markdown) |
| Heading heuristics | `backend/rag/parsing/heading_utils.py` | `extract_headings` (plain text/PDF), `extract_markdown_headings` (`#` syntax) |
| Facade | `backend/rag/parsing/document_parser.py` | `DocumentParser` — dispatches to the right parser by `file_type` |
| Exceptions | `backend/core/exceptions/parsing.py` | `ParsingError`, `UnsupportedFileTypeError` |

## Usage

```python
from rag.parsing.document_parser import DocumentParser

parser = DocumentParser()
parsed = parser.parse(content=file_bytes, filename="sample.pdf", file_type="pdf")

parsed.metadata.total_pages   # int
for page in parsed.pages:
    page.number                # 1-indexed
    page.text                  # extracted, cleaned plain text for that page
    page.headings              # best-effort list of heading strings
```

`file_type` uses the same values as `ALLOWED_EXTENSIONS` in `upload_service.py`: `"pdf"`,
`"txt"`, `"markdown"`. An unrecognized value raises `UnsupportedFileTypeError`.

## Parsing behavior by file type

| File type | Pages | Headings |
|---|---|---|
| PDF | One `ParsedPage` per PDF page, via PyMuPDF's `page.get_text("text", sort=True)` | Heuristic: short (≤80 char), unpunctuated lines that are `ALL CAPS` or `Title Case` |
| TXT | Single page (no native page concept) | Same heuristic as PDF |
| Markdown | Single page | Reliable: lines matching `#`–`######` syntax |

`sort=True` reconstructs reading order from PyMuPDF's text spans before returning a flat string —
critical for multi-column textbook layouts, where a naive top-to-bottom/left-to-right raster read
would otherwise interleave text from two side-by-side columns mid-sentence. The PDF/TXT heading
heuristic is still best-effort: it works on the plain text stream only (no font size/weight), so
it will misfire on documents that don't follow the short-capitalized-line convention.

## Text cleaning

Every parser routes its raw extracted text through `rag/parsing/text_cleaning.py` before it
becomes a `ParsedPage`. This is generic across the whole Samacheer Kalvi series (and any similarly
laid-out textbook) — nothing here is subject-specific.

Per-line artifact stripping (`strip_known_artifacts`), applied to every page independently:

| Artifact | Pattern | Example |
|---|---|---|
| InDesign export footer | `*.indd <n> <date> <time>` | `Political_Science_EM.indd 4 21-05-2019 15:22:11` |
| Publisher URL | `www.*` line | `www.tntextbooks.in` |
| Page number | Digits or a real roman numeral (`M{0,4}(CM\|CD\|D?C{0,3})...`), alone on the line | `4`, `iv` |
| QR-code caption | 4–8 char alphanumeric token containing **at least one digit** | `QR7F2K` |
| Bare timestamp | `date time`, no surrounding text | `21-05-2019 15:22:11` |

The QR-code pattern deliberately requires a digit so that short all-caps *words* — real headings
like `GLOSSARY`, or acronyms — are never mistaken for a scanner caption; an early version of this
pattern (`^[A-Z0-9]{4,8}$`, no digit requirement) silently deleted a `GLOSSARY` heading during
testing before this constraint was added. Likewise the page-number pattern uses genuine
roman-numeral grammar rather than "any combination of i/v/x/l/c/d/m", so a standalone heading word
built entirely from those letters (e.g. `CIVIL`, `MILD`) isn't misread as a page number.

Document-level cleaning (`clean_document_pages`, PDF only — needs multiple pages to work):

- `remove_repeated_lines` — drops any line that recurs verbatim across ≥35% of pages (running
  headers/footers, publisher boilerplate, recurring chapter banners), computed by frequency, not
  content, so it generalizes to any textbook.
- `dehyphenate` — rejoins words broken across a line by a trailing hyphen (`soci-\nety` → `society`).
- `normalize_whitespace` — collapses repeated spaces/blank lines while preserving paragraph breaks
  (`\n\n`).

TXT/Markdown use `clean_page_text` (strip artifacts → dehyphenate → normalize whitespace) since
repeated-line detection needs multiple pages to be meaningful.

## Dependencies

Added to `backend/requirements.txt`: `pymupdf==1.28.0` (AGPL/commercial dual-licensed; used here
under AGPL as an offline text-extraction library, no network calls). Replaces `pypdf` for text
extraction; `pypdf==5.1.0` is still a dependency because `rag/metadata/pdf_metadata_extractor.py`
uses `PdfReader` directly for the PDF info dictionary (`/Title`, `/CreationDate`).

## Known gaps / next steps

- Now called from [the ingestion pipeline](ingestion-pipeline.md), which reads the file back off
  disk (`{UPLOAD_DIR}/{document_id}{extension}`), calls `DocumentParser` through the new
  `IDocumentParser` interface, and transitions the document's `status` through
  `pending → processing → completed`/`failed`.
- No OCR — scanned/image-only PDFs will yield empty or near-empty page text.
- No API endpoint or route exposes parsing directly; it's a library-level module only.
- The repeated-line threshold (35% of pages) is a fixed constant; a book with very few pages per
  chapter section could theoretically have a legitimate recurring phrase caught by it.
