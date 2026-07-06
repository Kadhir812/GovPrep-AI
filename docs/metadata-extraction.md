# Knowledge Base — Metadata Extraction

Extracts descriptive metadata (title, page count, language, document type, creation date if
available, filename) from an already-uploaded file — no database access, no embeddings.

## Layers

| Layer | Path | Responsibility |
|---|---|---|
| Domain entity | `backend/domain/entities/extracted_metadata.py` | `ExtractedMetadata` dataclass |
| Domain interface | `backend/domain/interfaces/metadata_extractor.py` | `IMetadataExtractor` — `extract(content, filename) -> ExtractedMetadata` |
| Shared base | `backend/rag/metadata/single_page_extractor.py` | `SinglePageMetadataExtractor` — common logic for single-page formats (TXT, Markdown) |
| Extractors | `backend/rag/metadata/{pdf,txt,markdown}_metadata_extractor.py` | `PdfMetadataExtractor`, `TxtMetadataExtractor`, `MarkdownMetadataExtractor` |
| Language detection | `backend/rag/metadata/language_detector.py` | `detect_language` — wraps `langdetect` |
| Facade | `backend/rag/metadata/metadata_extractor.py` | `MetadataExtractor` — dispatches to the right extractor by `file_type` |
| Exceptions | `backend/core/exceptions/parsing.py` | Reuses `UnsupportedFileTypeError` from [document-parsing](document-parsing.md) |

Each extractor is built on top of the corresponding parser from
[`rag/parsing`](document-parsing.md) (`PdfParser`, `TxtParser`, `MarkdownParser`) rather than
re-implementing text extraction — metadata is derived from the already-parsed pages/headings.

## Usage

```python
from rag.metadata.metadata_extractor import MetadataExtractor

extractor = MetadataExtractor()
metadata = extractor.extract(content=file_bytes, filename="sample.pdf", file_type="pdf")

metadata.filename        # "sample.pdf"
metadata.document_type    # "pdf" / "txt" / "markdown"
metadata.page_count       # int
metadata.title             # str | None
metadata.language          # ISO 639-1 code, e.g. "en", or None if undetectable
metadata.created_at        # datetime | None
```

`file_type` uses the same values as `ALLOWED_EXTENSIONS` in `upload_service.py`. An unrecognized
value raises `UnsupportedFileTypeError`.

## Field extraction rules

| Field | PDF | TXT / Markdown |
|---|---|---|
| `title` | `/Title` from the PDF info dictionary, else the first detected heading, else the filename stem | The first heading (Markdown `#`, or the TXT heading heuristic), else the first non-blank line, else the filename stem |
| `page_count` | Number of PDF pages | Always `1` (no native page concept) |
| `language` | Detected via `langdetect` over the full concatenated page text | Detected via `langdetect` over the page text |
| `created_at` | `/CreationDate` from the PDF info dictionary, parsed by `pypdf` into a `datetime`, or `None` if absent | Always `None` — no reliable creation date can be derived from raw bytes alone |
| `filename` | Passed through as given | Passed through as given |

`language` is `None` when the text is empty or too short/ambiguous for `langdetect` to produce a
confident result (it raises internally; the wrapper catches this and returns `None`).

## Dependencies

Added to `backend/requirements.txt`: `langdetect==1.0.9` (pure-Python, Apache 2.0 license,
statistical language detection — best-effort, not guaranteed accurate on short text).

## Known gaps / next steps

- Now called from [the ingestion pipeline](ingestion-pipeline.md) (through the new
  `IDocumentMetadataExtractor` interface); `language` and `page_count` are persisted onto the
  `Document` row (see [metadata-storage.md](metadata-storage.md)). `title` is extracted but not
  persisted — the document's `title` column is set once at upload time from the filename and is
  never overwritten by extraction.
- PDF title/creation-date rely on the document's info dictionary; PDFs using XMP metadata
  streams instead (increasingly common from modern tools) won't expose these via `pypdf`'s
  `.metadata` property.
- `language` reflects the dominant language of the whole document; no per-page or mixed-language
  detection.
