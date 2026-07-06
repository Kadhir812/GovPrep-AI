# Knowledge Base — Query Processing

Turns a raw user query string into a normalized, keyword-extracted `ProcessedQuery` object. No
retrieval and no LLM call happen here — this is purely lexical preprocessing that a future
retrieval stage would consume.

## Layers

| Layer | Path | Responsibility |
|---|---|---|
| Domain entity | `backend/domain/entities/processed_query.py` | `ProcessedQuery` — `original_query`, `normalized_query`, `keywords` |
| Domain interface | `backend/domain/interfaces/query_processor.py` | `IQueryProcessor` — `process(query: str) -> ProcessedQuery` |
| Abbreviations | `backend/rag/query_processing/abbreviations.py` | Pluggable `DEFAULT_ABBREVIATIONS` dict |
| Normalizer | `backend/rag/query_processing/normalizer.py` | `collapse_whitespace`, `expand_abbreviations`, `normalize_text` |
| Keyword extractor | `backend/rag/query_processing/keyword_extractor.py` | Stopword list + `extract_keywords` |
| Processor | `backend/rag/query_processing/query_processor.py` | `QueryProcessor` — orchestrates the three steps above |

This follows the same split used by [document-structuring.md](document-structuring.md)
(`heading_rules.py`/`content_type_rules.py` kept separate from `DocumentStructurer`): pluggable
data lives in its own file, so it can be swapped via constructor injection without touching the
processor's logic.

## Usage

```python
from rag.query_processing.query_processor import QueryProcessor

processor = QueryProcessor()  # or QueryProcessor(abbreviations={"FR": "Fundamental Rights", ...})
result = processor.process("What   is    FR  and DPSP?")

result.original_query    # "What   is    FR  and DPSP?" - verbatim input, untouched
result.normalized_query  # "what is fundamental rights and directive principles?"
result.keywords          # ("fundamental", "rights", "directive", "principles")
```

## Processing steps

1. **Collapse whitespace** — `str.strip()` plus collapsing any run of spaces/tabs/newlines to a
   single space.
2. **Expand abbreviations** — whole-word, case-insensitive regex match against the injected
   abbreviation map (default: `FR` → `Fundamental Rights`, `DPSP` → `Directive Principles`).
   Word-boundary matching means `fr` inside `for` or `friend` is never touched. This runs before
   lowercasing so the case-insensitive match stays unambiguous.
3. **Lowercase** — produces the final `normalized_query`.
4. **Extract keywords** — tokenize the normalized query (`[a-z0-9]+`), drop stopwords and tokens
   shorter than 2 characters, dedupe while preserving first-seen order.

## Why the stopword list excludes "state" and "list"

`_STOPWORDS` in `keyword_extractor.py` deliberately omits words that read as generic function
words in most contexts but are themselves core Political Science subject matter in this textbook
series — "State" (as in *State* vs. *Union*, essential elements of a *State*) and "List" (*Union
List*, *State List*, *Concurrent List*, see the Samacheer Kalvi Political Science syllabus).
Filtering them out would silently break keyword extraction for exactly the queries this system
exists to answer. A handful of instructional exam-question verbs (`explain`, `discuss`,
`describe`, ...) are filtered instead, since those add no topical signal.

## Dependencies

None beyond the standard library (`re`) — no NLP library (spaCy, NLTK) was added, consistent with
how [document-chunking.md](document-chunking.md#dependencies) and
[document-parsing.md](document-parsing.md) keep their text-processing dependency-free.

## Known gaps / next steps

- Not wired into any API route — this is a library-level module only, consistent with every RAG
  stage before it initially was (see [document-parsing.md](document-parsing.md)).
- Keyword extraction is single-word tokenization only; multi-word expansions like "Fundamental
  Rights" become two separate keywords (`fundamental`, `rights`) rather than one phrase, and there
  is no stemming/lemmatization (e.g. "parties" and "party" are treated as distinct tokens).
- `DEFAULT_ABBREVIATIONS` only has the two entries named in the original spec (`FR`, `DPSP`) —
  extending it for other common exam abbreviations is a matter of adding entries to that dict, not
  changing any logic.
