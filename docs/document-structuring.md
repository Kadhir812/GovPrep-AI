# Knowledge Base - Document Structuring

Builds a semantic layer between parsed pages and chunks. Structuring turns page-level text into logical `DocumentSection` objects with heading paths, content types, and page ranges, without changing `ParsedDocument` itself.

## Layers

| Layer | Path | Responsibility |
|---|---|---|
| Domain entity | `backend/domain/entities/structured_document.py` | `Heading`, `DocumentSection`, and `StructuredDocument` dataclasses |
| Domain interface | `backend/domain/interfaces/document_structurer.py` | `IDocumentStructurer` - `structure(document: ParsedDocument) -> StructuredDocument` |
| Heading rules | `backend/rag/structuring/heading_rules.py` | Pluggable `HeadingRule` list and `DEFAULT_HEADING_RULES` |
| Content type rules | `backend/rag/structuring/content_type_rules.py` | Keyword classification for `concept`, `exercise`, `glossary`, and `front_matter` |
| Structurer | `backend/rag/structuring/document_structurer.py` | Combines pages, detects headings, builds sections using a level-based heading stack |

## Usage

```python
from rag.structuring.document_structurer import DocumentStructurer

structurer = DocumentStructurer()
structured = structurer.structure(parsed_document)

for section in structured.sections:
    section.heading_path   # tuple[Heading, ...]
    section.text           # section body text, excluding heading lines
    section.content_type   # concept / exercise / glossary / front_matter
    section.page_start     # first physical page covered by this logical section
    section.page_end       # last physical page covered by this logical section
```

`DocumentStructurer` accepts injected heading rules and content-type keywords, so another textbook numbering convention can be supported without changing the chunker:

```python
structurer = DocumentStructurer(
    heading_rules=my_heading_rules,
    content_type_keywords=my_content_type_keywords,
)
```

## How Sections Are Built

The structurer joins all parsed pages into one continuous text stream, separated by blank lines. It records absolute page bounds while doing this, so later sections can map text offsets back to physical page numbers.

It then scans line by line and applies the configured `HeadingRule` list. Each detected `Heading` stores its title, hierarchy level, page number, and start/end offsets in the combined text. The default rules detect:

| Rule | Level | Example |
|---|---:|---|
| `unit` | 1 | `UNIT 1` |
| `section_number` | 2 | `1.2 Meaning of Sovereignty` |
| `subsection_number` | 3 | `1.2.1 Internal Sovereignty` |
| `all_caps` | 2 | `GLOSSARY` |
| `title_case` | 3 | `Forms Of Government` |

Sections are generated from the text between one heading and the next heading. A level-based stack preserves the current heading path: when a new heading appears at the same or higher level, lower headings are popped before the new heading is pushed. The resulting `heading_path` gives downstream chunks their full "where am I in the book" context.

Text before the first detected heading becomes a `front_matter` section.

## Content Types

Content type classification is intentionally simple and filter-friendly. The deepest heading title is lower-cased and matched against keyword groups:

| Content type | Default triggers |
|---|---|
| `exercise` | `evaluation`, `exercise`, `activity`, `debate`, `case study` |
| `glossary` | `glossary` |
| `front_matter` | Text before the first heading |
| `concept` | Default fallback |

This metadata lets retrieval later include or exclude exercises and glossary entries depending on the query type.

## Why This Exists

Page-based chunking loses semantic continuity: a concept explained across a page break becomes two unrelated chunks, and every downstream stage has to guess the heading context from local text. Structuring fixes that before splitting by creating sections that can span pages while still preserving page ranges for citations and filters.

`ParsedDocument` remains a raw parse result. `StructuredDocument` is the semantic interpretation used by chunking.
