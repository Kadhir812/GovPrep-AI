# Known issues — Study Agent / RAG retrieval

Tracker for open, unresolved issues found while testing the live Study Agent. Originally scoped to
`Class_11_Political_Science_English_2024_Edition` (document id
`d999a0c9-34ca-4585-ba82-2dff25391c88`); RAG-4 was found after also ingesting the full 942-page
`indian-polity-8_compress_removed` (document id `a175ea3a-1f4b-428c-ab45-0f8f2fcc4797`) into the same
collection. Companion to [rag-quality-session-2026-07-09.md](rag-quality-session-2026-07-09.md),
which has the full narrative and fix history — this file is just the scannable issue list. Update
status here as items get fixed.

| ID | Title | Status | Severity |
|---|---|---|---|
| [RAG-1](#rag-1-glossary-filter-blocks-in-body-definitions) | Glossary content-type filter blocks in-body definitions | Open (partial fix shipped) | High |
| [RAG-2](#rag-2-content-type-filter-reshuffles-top-k-composition) | Content-type filter changes top-k candidate composition | Open, undiagnosed | Medium |
| [RAG-3](#rag-3-list-phrasing-invites-fabricated-extra-list-items) | "List..." phrasing invites a fabricated extra list item | Open | Low–Medium |
| [RAG-4](#rag-4-person-name-abbreviations-misdetected-as-headings) | Person-name abbreviations (e.g. "V. Ramanathan") misdetected as headings | Open | Medium |
| [RAG-5](#rag-5-chapters-with-unnumbered-bold-subheadings-collapse-to-one-section) | Chapters using unnumbered bold sub-headings collapse into one giant section | Open, accepted tradeoff so far | Low (answers stay accurate; only citation-label precision suffers) |

---

## RAG-1: Glossary filter blocks in-body definitions

**Status:** Open — a scoped fallback was implemented and is correctly unit-tested, but does not
resolve the issue on the live corpus (see below).
**Severity:** High — any "define/definition/meaning of X" query fails outright when X is a real
textbook term that's defined in body prose but has no standalone Glossary entry.

**Symptom:** `"Define Public Opinion as given in the book."` and `"According to the textbook, what
is the definition of Public Opinion?"` both return `"I couldn't find enough evidence."` at
confidence 0.0, even though the book explicitly defines the term in Section 10.1/10.2.

**Root cause:** `FilterBuilder` (`agents/study/retrieval/filter_builder.py`) matches
"define"/"definition"/"meaning of" in the query and forces
`MetadataFilter(equals={"content_type": "glossary"})`. "Public Opinion" is defined in the book's
*prose* (`content_type="concept"`), not as its own Glossary entry — the hard filter excludes the
correct chunk entirely.

**Fix attempted:** `AgenticRagRetrieval.run()` (`agents/study/retrieval/agentic_rag.py`) now retries
once, unfiltered, if the glossary-filtered attempt returns fewer than `min_useful_chunks` (default
1). Shipped with 6 new unit tests (`tests/unit/agents/study/retrieval/test_agentic_rag_retrieval.py`),
219/219 unit tests passing.

**Why it doesn't fix the live case:** Verified directly against the real corpus —
`BM25Reranker` deliberately never returns an empty list (falls back to the incoming rank order
rather than discard a would-be match), and the glossary-filtered corpus has enough entries that
retrieval always pads results up to `rerank_top_k` (5), regardless of true relevance.
`len(retrieved_chunks)` is 5, never 0 — so no count-based threshold, however tuned, will ever
trigger the fallback for this query.

**Suggested next step:** Replace (or supplement) the count check with a relevance signal — e.g.
compare the glossary attempt's top rerank score against a minimum, or check whether the top glossary
hit's text actually contains the query's key terms — before deciding the glossary attempt
"succeeded."

**Repro:**
```
POST /api/v1/study/query {"question": "Define Public Opinion as given in the book."}
→ answer: "I couldn't find enough evidence.", confidence: 0.0
```

---

## RAG-2: Content-type filter reshuffles top-k candidate composition

**Status:** Open, not root-caused beyond the observation below.
**Severity:** Medium — affects at least one confirmed real question; unknown blast radius.

**Symptom:** For `"The book lists specific hindrances to public opinion formation. Pick two, and
explain how the functions of political parties are supposed to counteract them."`, the correct
"10.2 Hindrances" chunk does not appear in the top-5 context reaching the model when retrieved via
the real `AgenticRagRetrieval` + `FilterBuilder` path (content_type filter = "concept"), while an
unrelated "8.1 Liberalism" chunk does. Reconstructing the same query through
`RagRetrievalService.retrieve()` directly, with no metadata filter, *does* surface the "10.2
Hindrances" chunk (ranked 3rd of 5).

**What's ruled out:** Both the "10.2 Hindrances" and "8.1 Liberalism" chunks have
`content_type="concept"` — the filter isn't excluding either of them by type. Applying the filter
must be reshuffling which *other* candidates get excluded from the pool, which changes which chunks
end up competing for the remaining top-5 slots — but this hasn't been traced further (e.g. into
`HybridRetriever`'s RRF fusion or `BM25Reranker`'s candidate pool logic).

**Suggested next step:** Instrument `HybridRetriever`/`BM25Reranker` to log/compare the full
candidate pool (not just top-5) for this query with and without the metadata filter applied, to see
exactly which candidates are being displaced and why.

---

## RAG-3: "List..." phrasing invites a fabricated extra list item

**Status:** Open — generation-layer, not retrieval. Reproduced twice.
**Severity:** Low–Medium — factually wrong but plausible-sounding, could mislead exam prep.

**Symptom:** `"List the essential elements of the State."` answers with 5 elements, adding one not
in the book (book explicitly says sovereignty is "the **fourth**" of four essential elements —
Population, Territory, Government, Sovereignty). Reproduced across two separate runs, each time
fabricating a *different* 5th item ("Recognition" on the first run, "Society" on the second) — same
retrieval/citations both times, so the extra item is pure generation-layer variance, not a
retrieval bug.

**What's ruled out:** The sibling question `"State the essential elements of a State according to
the book."` correctly answers 4 elements in both runs — same underlying content, different
phrasing, different (correct) outcome. Citations for the "List..." question are the same 2 real
book sections in both runs (Section 2.1, Section 2.2), so the model *did* have the correct,
sufficient context each time; it added the extra item despite that.

**Suggested next step:** Worth investigating why "List..." specifically invites padding (e.g. does
`Intent` classification or the per-intent prompt template treat "list" differently in a way that
loosens grounding?) before trying another grounding-instruction tweak blind.

---

## RAG-4: Person-name abbreviations misdetected as headings

**Status:** Open. Found while testing the full 942-page Indian Polity book.
**Severity:** Medium — answers stay factually correct, but the citation label shown to a student is
wrong/confusing (points to a person's name instead of the actual topic).

**Symptom:** Real citations from a 25-question test batch against the Indian Polity book:
- `"What is the role of the Vice-President of India?"` → one citation labeled
  `section="V Krishna Ayyer"` (should be a Vice-President-related heading; this is Justice V.R.
  Krishna Iyer's name, misread as a heading)
- `"What are the main features introduced by the 73rd Constitutional Amendment for Panchayati
  Raj?"` → **all 3** citations labeled `section="V Ramanathan"`, for content that is genuinely,
  correctly about Panchayati Raj features
- `"...74th Constitutional Amendment for Municipalities?"` → citation labeled
  `section="V P. Singh Government The National Front Government Under V P Singh"`

**Root cause:** `heading_rules.py`'s `alpha_upper` rule (`_ALPHA_UPPER_PATTERN`,
`^[A-Z]\.\s+[A-Z].*`) already has a guard for exactly this class of false positive —
`min_title_words=2`, with the comment "a single-letter marker with a one-word title is almost
always an initialed person's name ('K. Kamaraj'), not a heading." That guard only checks the
*word count*, so it correctly rejects a bare two-word name ("K. Kamaraj" → title is the 1-word
"Kamaraj" → rejected), but does **not** reject a name followed by a multi-word phrase ("V.
Ramanathan" followed immediately by more prose that reads as a 2+-word "title", or a name attached
to a role description like "V. P. Singh Government..."). The existing guard's word-count threshold
doesn't distinguish "real 2+-word heading" from "person's name + incidental following words".

**Suggested next step:** The existing guard catches the single-word case; this needs a
complementary check — e.g. cross-reference against a "known title-case full name" pattern (single
initial + capitalized surname, optionally repeated), or require the following word(s) to not
immediately continue as flowing prose/a sentence fragment. Should be designed and tested against
real instances from this book, since named-person references (case citations, historical office
holders) are frequent in this specific book's content in a way they weren't in the original TN
textbook.

---

## RAG-5: Chapters with unnumbered bold sub-headings collapse to one section

**Status:** Open, currently an accepted tradeoff — verified not to hurt answer accuracy, only
citation-label precision.
**Severity:** Low, given the verification below — could be revisited if citation precision becomes
a priority.

**Symptom:** `heading_rules.py` detects section structure via decimal numbering (`6.4`, `5.2.5`),
roman/alpha markers, or a semantic whitelist (Glossary/Evaluation/...) — none of which apply to a
book whose sub-headings are just bold, unnumbered standalone lines ("Amending Act of 1781", "Simon
Commission"). Confirmed on both a 14-page sample and the full 942-page Indian Polity book: **85.4%
of the 1641 ingested chunks have no sub-heading label at all** — content is labeled only by chapter
(e.g. `section="CHAPTER 39 Panchayati Raj"` for every chunk in that chapter, regardless of which
specific topic within it the chunk covers).

**What's ruled out:** Verified directly - the real sub-headings ("Amending Act of 1781", "Pitt's
India Act of 1784") are `Calibri-Bold` (font flags=16), while non-heading bold lead-in sentences
("The features of this Act were as follows:") are `Calibri-BoldItalic` (flags=18) - a real,
distinguishing signal exists in the PDF's font data, but the current parser (`pdf_parser.py`)
discards font/weight information entirely and only extracts plain text, so this signal isn't
available to `heading_rules.py` today.

**Verified NOT to break answer quality:** Ran 25 questions against the full book - every answer
came back accurate and well-grounded despite the generic labels, because per-chunk page ranges
(fixed earlier this session) still discriminate precisely, and the chunk *text* still carries full
topic specificity for retrieval even though the *label* doesn't. Citations read as e.g. `"CHAPTER
39 Panchayati Raj, Page 8"` instead of `"Simon Commission, Page 8"` - less informative, not wrong.

**Suggested next step:** Only worth fixing if citation-label precision (not answer accuracy) becomes
a priority - would require extending `pdf_parser.py` to preserve font-weight metadata per line, plus
a new heading-detection rule keyed on bold-non-italic standalone lines. Not attempted this session.
