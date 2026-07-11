# RAG quality session — 2026-07-09

Point-in-time verification snapshot, same posture as `backend-live-verification.md`: not a
per-stage doc, but a record of one focused debugging session against the live Study Agent,
triggered by manually testing `POST /study/query` with hand-written questions against the real
ingested textbook (`Class_11_Political_Science_English_2024_Edition`, document id
`d999a0c9-34ca-4585-ba82-2dff25391c88`, 312 pages, 652 chunks after the fixes below). Re-verify
before trusting specifics if the corpus or model versions change.

## Fixes shipped this session (all verified against the real book, not just synthetic tests)

1. **Per-chunk page ranges** (`rag/chunking/{text_splitter,section_chunker,recursive_chunker}.py`,
   `rag/structuring/document_structurer.py`, `domain/entities/structured_document.py`). Previously
   every chunk of a multi-chunk section inherited the *whole section's* `page_start`/`page_end`
   (documented, invariant-checked design in `validate_chunking.py` — not an oversight). Redesigned
   (by request) so each chunk's page range is resolved from its own character offset, via explicit
   `(text, start, end)` triples threaded through the splitter (length-derived offsets broke once
   `_coalesce_small_pieces` re-joins fragments with a synthetic `"\n\n"` separator that can differ
   in length from the original — fixed by carrying real offsets, not reconstructing them from
   text length). `validate_chunking.py`'s invariant changed from page-range *equality* to
   *containment* (chunk's range ⊆ section's range). Verified: UNIT 15's `Evaluation` section (16
   chunks) went from all 16 reporting `pages 300-312` to a correctly narrowing sequence
   (`300-301` → `311-312`).

2. **Citation display filtered to what the model actually cited**
   (`agents/study/formatting/study_response_formatter.py`). Previously showed one citation per
   *retrieved* chunk always (by design, in `CitationGenerator` — a deliberate "never depend on the
   model's self-report" contract for the underlying generic RAG citation list). At the Study Agent
   response layer specifically, this meant retrieved-but-unused chunks (e.g. a same-keyword match
   from an unrelated unit) were shown as sources even when the answer never referenced them.
   `StudyResponseFormatter` now filters to `generated_answer.citations` (the model's
   `citations_used`), falling back to the full list only if nothing was cited. `CitationGenerator`
   itself is unchanged — still used as-is by `RagPipeline`/the retrieval evaluator.

3. **Heading-detection false positive on numeric data**
   (`rag/structuring/heading_rules.py`). `_trim_numbered_heading_tail` only validates title words
   *after* the first one, so a decimal number immediately followed by a lowercase unit word
   (`"65.6 percent women."`, `"50.8 million tonnes in 1950-51"`) survived untouched and got
   mistaken for a real `"N.N Title"` section heading — confirmed live in an actual citation
   (`Section 65.6`) surfaced by a real test question. Added a guard requiring a heading's title to
   start on a capitalized/all-caps/digit-led word (the same test the function already uses
   elsewhere). Verified: zero false positives across all 123 decimal-numbered headings in the real
   book (was 2+); `validate_chunking.py` still passes at 100% coverage (652 chunks, down from 653 —
   the two bogus sections' content correctly merged back into their real parent sections).

All three fixes were re-ingested into the live Chroma + Postgres store (delete-old-after-insert-new
ordering, so a mid-run failure never leaves a data gap). 213/213 unit tests pass after each change.

## Grounding instruction tweak

`agents/study/prompting/templates.py`'s `GROUNDING_INSTRUCTIONS` gained one line: don't state a
specific pairing/correlation (e.g. a Right with "its" Duty) unless the context itself draws that
connection. Prompted by inspecting the actual `BuiltPrompt` sent for a "Right vs Duty" question —
the retrieved context contained a scrambled Fundamental Rights infographic (a grid/diagram
flattened into confusing reading order by the PDF text extractor — a parsing limitation, not
something this session's fixes touch) that genuinely mentions "Right to Freedom" and "exploitation",
so the model wasn't inventing the *Right* — but it did invent a generic "duty to comply with laws"
pairing the context never states. This is a narrow, targeted addition, not a rewrite.

## What retrieval did *not* need fixing

Reconstructing the actual prompt for the original "hindrances to public opinion" question (via
`AgenticRagRetrieval` with the real `FilterBuilder` engaged, not a bypassed direct retrieval call)
showed the correct "10.2 Hindrances" chunk was *not* in the top-5 context that reached the model,
while an unrelated "8.1 Liberalism" chunk was. Checked both chunks' `content_type` — both are
`"concept"`, so the content-type filter isn't excluding either by type; applying it just reshuffles
which candidates compete for the limited top-5 slots enough to change the outcome for this specific
query. This is a retrieval-ranking side effect, not something a prompt-wording change can fix — left
as an open, undiagnosed-in-depth finding (see below), not something this session attempted to fix.

## New finding: `FilterBuilder`'s glossary-keyword trigger is too blunt (unfixed)

Ran 25 new questions through the real production pipeline (same construction as
`get_study_agent_pipeline`, real OpenAI `gpt-4o-mini`, real Postgres session), 5 each across: list
questions, "state the following", "according to the textbook", rights/duties, and definitions.
**"Define Public Opinion" failed with `"I couldn't find enough evidence"` (confidence 0.0) on both
phrasings tried.** Root cause: `FilterBuilder` (`agents/study/retrieval/filter_builder.py`) matches
the word "define"/"definition" in the query and forces `MetadataFilter(equals={"content_type":
"glossary"})` — but "Public Opinion" is genuinely defined in the book's own *prose* (Section 10.1/
10.2, concept content_type), not as a standalone Glossary entry. Forcing `content_type=glossary`
guarantees failure for any term defined in-body but absent from a formal Glossary list. Confirmed
100% reproducible (both "According to the textbook, what is the definition of Public Opinion?" and
"Define Public Opinion as given in the book." failed identically). **Not fixed this session** —
flagged as the most significant open item; a real fix likely means the glossary filter should be a
soft boost/rerank signal rather than a hard content_type exclusion, or should fall back to an
unfiltered retry when the glossary-filtered result set doesn't actually contain the queried term.

## Batch results summary (25 questions, 5 categories)

| Category | Correct/well-grounded | Issues found |
|---|---|---|
| List questions | 4/5 | "List essential elements of State" added an unsupported 5th element ("Recognition") — the book explicitly says sovereignty is "the **fourth** essential element" (verified in the actual chunk text), so there are only 4. Same question phrased as "State the essential elements..." correctly answered 4. |
| State the following | 5/5 | All verified consistent with source (Sovereignty, ECI functions, Legal vs Moral Rights, Party systems). |
| According to the textbook | 3/5 | Both "definition of Public Opinion" phrasings failed (see glossary-filter bug above). |
| Rights/duties | 5/5 | Fundamental Rights list correctly reconstructed from the scrambled infographic without inventing a false Duty pairing (grounding tweak holding up); Right to Life/Personal Liberty answer matches source almost verbatim. |
| Definitions | 4/5 | Liberty, Justiciable, Sovereignty, Political Party definitions all verified accurate (Liberty/Justiciable are exact verbatim glossary matches); "Define Public Opinion" failed (same bug). |

Net: 21/25 correct and well-grounded, 2/25 fail identically on the known glossary-filter bug, 1/25
has a minor factual overreach (extra "Recognition" element), 1/25 (the original "hindrances"
question) traced to the retrieval-ranking side effect above. Confidence scores tracked answer
quality reasonably well — both failures scored exactly 0.0, and the weaker/more general answers
(Sovereignty definition, Legal vs Human/Moral Rights) scored lowest (0.64–0.70) among the successes.

## LLM inference: which provider

`FallbackAnswerGenerator` (`api/v1/dependencies/study.py`) wraps `OpenAIAnswerGenerator` (primary,
`gpt-4o-mini`) with `GroqAnswerGenerator` (fallback, `llama-3.3-70b-versatile`) — Groq is only
called if OpenAI's chat completions raise `AnswerGenerationError` (rate limit, connection/timeout,
or server error after 3 retries); it is not a blend, and isn't invoked at all while OpenAI
succeeds. Verified live: OpenAI is currently working (`gpt-4o-mini` answered directly in every test
this session) — Groq is idle. This corrects an older, stale note in project memory claiming OpenAI
had no usable credits as of an earlier snapshot (`docs/backend-live-verification.md`, 2026-07-05).

## Follow-up: `FilterBuilder` glossary-fallback fix (shipped, verified partial)

Implemented a scoped fallback in `AgenticRagRetrieval.run()` (`agents/study/retrieval/agentic_rag.py`):
if the filter `FilterBuilder` returned was specifically `content_type=glossary` (checked via a new
public `GLOSSARY_CONTENT_TYPE` constant exported from `filter_builder.py`, no interface changes) and
the first retrieval returns fewer than `min_useful_chunks` (constructor param, default 1), retry once,
unfiltered, and use that result instead. Six new unit tests added to
`tests/unit/agents/study/retrieval/test_agentic_rag_retrieval.py` covering: glossary hit → no
fallback; glossary miss → exactly one unfiltered retry, its result wins; unknown term → both attempts
empty, still exactly two calls total (no infinite loop); non-glossary filter → never triggers even at
zero results; `None` filter → never triggers; configurable `min_useful_chunks`. 219/219 unit tests
pass (213 + 6 new).

**Verified against the real corpus that this does *not* close the live "Define Public Opinion" bug**,
and re-ran the full 25-question batch (identical questions) to confirm precisely what changed and
what didn't:

- Both "Define Public Opinion" phrasings are still `"I couldn't find enough evidence."` /
  confidence 0.0 — byte-for-byte unchanged from the pre-fix run. Root cause, confirmed directly
  against live Chroma: `BM25Reranker` deliberately never returns an empty list (it falls back to the
  incoming rank order rather than discard a would-be vector-only match — see its own docstring), and
  the glossary-filtered corpus has enough entries that Chroma/BM25 always pad the result up to
  `rerank_top_k` (5) regardless of true relevance. `len(retrieved_chunks)` is 5, never 0 — so no
  count-based threshold (however it's tuned) will ever fire for this case. The fallback is real,
  correctly implemented, and fully proven by its unit tests (which use fakes that *can* return zero,
  by design) — it simply doesn't reach the trigger condition in this specific live corpus/reranker
  combination. A working live fix needs a *relevance* signal (e.g. the top result's rerank score, or
  whether any candidate's text actually contains the query's key terms), not a count.
- Every *other* answer's citations and confidence scores are byte-for-byte identical between the
  before/after runs (only free-text wording varies slightly — expected non-determinism at
  `temperature=0.0` on OpenAI's serving side, not a behavior change). This confirms the fallback
  change has zero effect on any non-glossary-starved query, as designed.
- The "List the essential elements of the State" 5th-element overreach recurred on re-run, but with
  a *different* fabricated item each time ("Recognition" in the first run, "Society" in the
  second) — confirming this is a real, repeatable pattern tied to the "List..." phrasing
  specifically (its "State the essential elements..." sibling question answered correctly, 4
  elements, in both runs). This is pure generation-layer variance, unrelated to retrieval or any
  fix in this doc.

## Open items (not fixed this session)

- **`FilterBuilder`'s glossary path still fails live "Public Opinion"-style queries** even after the
  scoped fallback above, because the reranker's "never truly empty" guarantee means a count-based
  trigger can't distinguish "found the right thing" from "found 5 irrelevant glossary entries
  padding out the pool." Next step would be a relevance-based trigger (e.g. compare the glossary
  attempt's top score against the unfiltered attempt's, or check keyword overlap between the query
  and the top glossary hit) rather than `len(retrieved_chunks)`.
- The retrieval-ranking side effect where enabling the content-type filter changes which chunks
  compete for top-k slots enough to exclude a correct, same-content-type chunk for at least one
  real question — not root-caused beyond "the filter changes candidate composition, not just
  which types are allowed."
- Occasional generation-layer overreach into general political-science knowledge beyond the
  textbook's specific claims — reproduced twice now on "List the essential elements of the State"
  (a different fabricated 5th element each time), and in the original test's Q10 Duty-pairing
  (partially mitigated by this session's grounding-instruction tweak but not eliminated). Phrasing
  the same question as "State the essential elements..." avoided it both times, which may be worth
  investigating as its own lead (why does "List" specifically invite padding?) rather than tuning
  grounding instructions further blind.
