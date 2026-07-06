# Knowledge Base — Prompt Builder

Turns a user's question and a list of already-retrieved chunks into a structured prompt ready to
hand to an LLM's chat API. No LLM call happens here — this module only assembles text.

## Layers

| Layer | Path | Responsibility |
|---|---|---|
| Domain entities | `backend/domain/entities/{citation,built_prompt}.py` | `Citation` (marker, chunk_id, label), `BuiltPrompt` (system_prompt, user_prompt, citations) |
| Domain interface | `backend/domain/interfaces/prompt_builder.py` | `IPromptBuilder` — `build(user_query, chunks) -> BuiltPrompt` |
| Templates | `backend/rag/prompting/prompt_templates.py` | Pluggable `DEFAULT_SYSTEM_INSTRUCTIONS`, `NO_CONTEXT_NOTICE`, `ANSWER_INSTRUCTION` |
| Citation labels | `backend/rag/prompting/citation_formatter.py` | `build_citation_label` — chunk metadata → human-readable source label |
| Builder | `backend/rag/prompting/prompt_builder.py` | `PromptBuilder` — orchestrates the above |

Input is a plain `user_query: str` (the original question, not the normalized/lowercased form
from [query-processing.md](query-processing.md) — this text is shown to a human-facing LLM, so
casing and punctuation are preserved) and `chunks: list[ScoredChunk]`, typically the output of
[retrieval-reranker.md](retrieval-reranker.md) or [hybrid-retrieval.md](hybrid-retrieval.md)
directly.

## Usage

```python
from rag.prompting.prompt_builder import PromptBuilder

builder = PromptBuilder()
prompt = builder.build("What is FR?", reranked_chunks)

prompt.system_prompt   # instructions: grounding, citation, conciseness rules
prompt.user_prompt     # "Question: ...\n\nContext:\n[1] (...)\n...\n\nAnswer using only..."
prompt.citations        # tuple[Citation, ...] - marker "[1]" -> chunk_id -> human label
```

`system_prompt`/`user_prompt` map directly onto a chat-style API's role messages, e.g.:
```python
messages = [
    {"role": "system", "content": prompt.system_prompt},
    {"role": "user", "content": prompt.user_prompt},
]
```

## What's included, per the four requirements

| Requirement | Where |
|---|---|
| User question | `user_prompt`'s `Question: {user_query}` line, verbatim |
| Retrieved context | Each chunk's `text`, one per numbered section in `user_prompt`'s `Context:` block |
| Instructions | `system_prompt` (grounding/citation/conciseness rules) + the trailing `ANSWER_INSTRUCTION` line in `user_prompt` |
| Citation placeholders | `[1]`, `[2]`, ... markers inline in the context block, backed by `prompt.citations` mapping each marker to its `chunk_id` and a human-readable label |

## Citation labels

`build_citation_label` reads a chunk's flat metadata (`unit`, `section`, `heading`, `page_start`,
`page_end` — the shape `DocumentIngestionPipeline._build_vector_metadata` stores per chunk, see
[ingestion-pipeline.md](ingestion-pipeline.md)) and produces something like
`"8.1 Liberalism, Pages 100-102"`. It prefers `section`, falls back to `heading`, then `unit`, and
degrades to `"Unknown source"` if none are present — labels are best-effort display text, not a
validated contract, so a missing field never raises.

## Why `citations` is returned separately from the rendered text

The `[1]`/`[2]` markers embedded in `user_prompt` are just text as far as the LLM is concerned —
resolving `[1]` back into an actual clickable source (chunk id, page range) after the LLM responds
requires the same mapping the builder used to generate the marker in the first place. Returning
`citations` alongside the rendered prompt means a caller doesn't have to re-derive that mapping
from the chunks separately, and the numbering is guaranteed to match exactly what's inside
`user_prompt` since both come from the same `enumerate(chunks, start=1)` pass.

## Modularity

`system_instructions` is a constructor parameter (`PromptBuilder(system_instructions=...)`),
defaulting to `DEFAULT_SYSTEM_INSTRUCTIONS` — swappable per book/subject/tone without touching
`PromptBuilder` itself, the same pluggable-default pattern used by `DEFAULT_HEADING_RULES`
(structuring) and `DEFAULT_ABBREVIATIONS` (query processing).

## Edge cases

- Empty `chunks` → context block becomes `NO_CONTEXT_NOTICE` ("No relevant context was found for
  this question."), `citations` is `()`. The prompt still asks the LLM to answer only from
  context, so an empty-context prompt naturally pushes the LLM toward saying it can't answer,
  consistent with the system prompt's own grounding instruction.
- `page_start == page_end` renders `"Page 103"`; otherwise `"Pages 100-102"` — matches the same
  singular/plural convention used in
  [embedding-service.md](embedding-service.md#contextual-embedding).

## Known gaps / next steps

- No LLM call, by design — nothing here sends `system_prompt`/`user_prompt` anywhere. Actually
  calling an LLM with this prompt and parsing citations back out of its response is a separate,
  not-yet-built stage.
- No token-budget trimming — if the retrieved chunks' combined text exceeds a model's context
  window, `PromptBuilder` doesn't truncate or summarize; that's the caller's responsibility today.
- No conversation history / multi-turn support — `build()` takes one question and one context
  set, not a running chat transcript.
