# Study Agent — Study Modes (Phase 2 Module 1)

Adds 7 required response styles to the Study Agent — Explain, Simplify, Compare, Examples, Key
Points, Short Notes, Revision Notes — by extending the existing intent engine, not by building
anything new. Retrieval, orchestration, citations, and confidence scoring are provably
unchanged: a study mode only changes how the answer is phrased, never what it's grounded in.

## Why no new architecture was needed

`StudyPromptBuilder.build(user_query, intent, chunks)` already picked a system-prompt
instruction from `INTENT_INSTRUCTIONS[intent]`, a plain `dict[Intent, str]`
(`agents/study/prompting/templates.py`) — this **is** "intent classification routing to a
dedicated prompt template," already built and already wired through `StudyAgentPipeline.run()`
for the original four intents (Explain/Compare/Example/Summarize). Adding a study mode is
therefore: add an `Intent` enum member, add its keyword rules, add its instruction string. Zero
changes to `StudyAgentPipeline`, `AgenticRagRetrieval`, `FilterBuilder`, routes, schemas, or the
graph layer — none of them branch on the specific intent value (verified by grep: only
`templates.py` and the intent-detection files reference `Intent.` by name anywhere outside
tests).

## Mode → keyword ownership

| Mode | `Intent` | Trigger keywords |
|---|---|---|
| Explain | `EXPLAIN` | explain, describe, define, definition, elaborate, discuss, what is/are, how does/do, why, characteristics *(unchanged, generic fallback — stays last in rule-dict order)* |
| Simplify | `SIMPLIFY` | simplify, simplified, simple terms/words, easy words, layman('s terms), easier to understand |
| Compare | `COMPARE` | compare, comparison, difference(s), versus, vs, distinguish, differentiate, contrast *(unchanged)* |
| Examples | `EXAMPLE` | example(s), instance, illustrate, demonstrate, sample *(unchanged)* |
| Key Points | `KEY_POINTS` | key point(s), main points, important points, highlights, bullet points, pointwise, **enumerate, outline** *(moved from Summarize)* |
| Short Notes | `SHORT_NOTES` | short note(s), brief notes, quick notes, **in brief**, briefly *(moved from Summarize)* |
| Revision Notes | `REVISION_NOTES` | revision note(s), exam notes, revise, for revision, quick/last-minute revision |
| *(bonus, not a required mode)* | `SUMMARIZE` | summarize, summarise, summary, overview, recap, in short, list(0.5) — unchanged, still fully functional, just no longer owns "key points"/"outline"/"enumerate"/"in brief" |

Three phrases moved off `SUMMARIZE` because "Key Points" and "Short Notes" are now first-class,
separately-prompted modes that need to own those exact asks outright — leaving them on both
intents would have let a query score two intents equally and let dict order silently decide
which prompt template actually ran.

**One real collision found and fixed during testing**: `SHORT_NOTES`'s original `"notes on"`
trigger is a substring of `"revision notes on X"` / `"exam notes on X"`, tying with (and, on
dict order, beating) `REVISION_NOTES`'s own phrase for exactly the kind of question it's meant
to own. Dropped the trigger; `"short notes"/"brief notes"/"quick notes"` don't have this
problem since none of them are substrings of a revision/exam-notes phrasing.

Same weighted-rule mechanism as before (`agents/study/intent/keyword_rules.py`'s
`IntentRule`/`DEFAULT_INTENT_RULES`, `IntentClassifier`'s max-score-wins with dict-order
tie-break): a query can match multiple intents' keywords at once; confidence is the winner's
share of total matched weight.

## Why retrieval is provably unaffected

`FilterBuilder.build()`'s content-type routing was never keyed on intent *value* — it checks
glossary/exercise keyword patterns first (regardless of intent), then falls through to a single
default branch (`content_type IN (concept, table)`) for **every** intent that isn't glossary/
exercise-triggered and has real confidence. That default branch doesn't inspect which intent won
at all. So the four new study-mode intents fall into the exact same branch the original four
already used — nothing to change, nothing that could regress.

Verified two ways:
- **Unit**: `test_filter_builder.py::TestIntentMappedToConcept` now parametrizes over
  `list(Intent)` (all 8) instead of a fixed 4-item list, plus an explicit
  `test_every_study_mode_produces_the_identical_filter_as_explain` doing a byte-for-byte
  `MetadataFilter` equality check against the `EXPLAIN` baseline, with and without
  book/subject scoping.
- **Live**: the smoke test below shows retrieved `content_type` sets identical to what Compare/
  Example already produced before this change (tables included where relevant).

## Verified behavior

**Unit** (41 new tests, 364 total passing):
- `test_intent_classifier.py` (new) — each mode reachable via representative real-world
  phrasing; per-mode keyword coverage; the moved-keyword regression guards above; a
  no-two-modes-share-a-winning-keyword sweep; fallback-to-Explain-at-zero-confidence unchanged.
- `test_templates.py` — `INTENT_INSTRUCTIONS` covers the full `Intent` enum (was a hardcoded
  4-item set, now `set(Intent)` so a future intent with no instruction fails the test, not a
  runtime `KeyError`); each new mode's instruction pinned to what makes its output
  recognizably different (bulleted list for Key Points, "exam-ready"/short for Short Notes,
  headings/numbered points for Revision Notes, simpler-language-but-keep-the-term-in-parens for
  Simplify); every mode still requires citation markers and still forbids dropping a specific
  fact.
- `test_filter_builder.py` — retrieval-preservation proof described above.

**Live smoke test** (`sessions/study-modes-smoke-test-2026-07-11.md`), real `StudyAgentPipeline`
run including a real LLM call, against Class 12 Political Science, one question per mode: **7/7**
correctly detected, retrieved only `concept`/`table` chunks (Compare and Example chunk sets
included table chunks exactly as before this change), every answer grounded with real citations,
zero insufficient-evidence refusals. Confirmed by reading the transcript: Key Points produced a
clean one-fact-per-bullet list with a citation marker per bullet; Simplify produced accessible
prose while staying grounded (two citations, no invented facts).

## Known gaps

- Mode is *detected* from phrasing only — there is no explicit `study_mode` field on
  `StudyQueryRequest`/the Study page UI to force a mode regardless of how the question is
  worded, matching the task's own framing ("detect the requested study mode using deterministic
  intent classification"). A future UI mode-picker would need a new request field plus a
  `FilterBuilder`-style explicit-override branch in the classifier - not built here.
- `KEY_POINTS` scored a tied 0.50 confidence on "What are the key points of X?" (both `EXPLAIN`'s
  "what are" and `KEY_POINTS`'s "key points" matched) - correctly resolved to `KEY_POINTS` via
  dict-order tie-break, but a genuinely ambiguous phrasing will always sit at lower confidence by
  the nature of a weighted-count classifier; this is honest, not a bug.
- `SUMMARIZE` remains fully functional but isn't exposed as one of the 7 named modes anywhere
  user-facing (no docs/UI call it out) - it's reachable only by its own remaining keywords
  (summarize, summary, overview, recap, "in short").
