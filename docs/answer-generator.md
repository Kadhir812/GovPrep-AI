# Knowledge Base — Answer Generator

Calls OpenAI to turn a `BuiltPrompt` (see [prompt-builder.md](prompt-builder.md)) into a
structured answer: the answer text, whether the retrieved context was actually sufficient to
answer, and which citations were used. No retrieval logic lives here — this module only ever sees
an already-built prompt, never a query string, chunks, or the vector/keyword indexes.

## Layers

| Layer | Path | Responsibility |
|---|---|---|
| Domain entity | `backend/domain/entities/generated_answer.py` | `GeneratedAnswer` — `answer`, `sufficient_evidence`, `citations`, `model` |
| Domain interface | `backend/domain/interfaces/answer_generator.py` | `IAnswerGenerator` — `generate(prompt: BuiltPrompt) -> GeneratedAnswer` |
| Exception | `backend/core/exceptions/answer_generation.py` | `AnswerGenerationError` |
| Generator | `backend/rag/generation/openai_answer_generator.py` | `OpenAIAnswerGenerator` |

## Usage

```python
from rag.generation.openai_answer_generator import OpenAIAnswerGenerator

generator = OpenAIAnswerGenerator(api_key=settings.openai_api_key)
result = generator.generate(built_prompt)

result.answer               # str
result.sufficient_evidence  # bool - True only if the model judged the context adequate
result.citations             # tuple[Citation, ...] - only the ones actually used, resolved from BuiltPrompt.citations
result.model                 # "gpt-4o-mini" (or whatever model was configured)
```

## Structured output, not prose-parsing

The API call uses OpenAI's structured outputs (`response_format={"type": "json_schema", ...}`,
`strict: True`) requesting exactly:
```json
{"answer": "...", "sufficient_evidence": true, "citations_used": ["[1]", "[2]"]}
```
This was a deliberate choice over asking for a plain-text answer and heuristically detecting
phrases like "I don't have enough information" — that approach is fragile (depends on the model
phrasing refusal in a way a regex happens to catch) and gives no reliable way to know exactly
which citations were used. Structured outputs make `sufficient_evidence` and `citations_used`
first-class, schema-guaranteed fields instead.

## Marker matching is normalized, not exact-string

`citations_used` entries are matched back to `BuiltPrompt.citations` by extracting digits only
(`_marker_key`), not by exact string equality. This was found to matter empirically: in testing,
gpt-4o-mini returned `"citations_used": ["1"]` (no brackets) in the same response where the answer
prose itself wrote `"...against the State [1]."` (with brackets) — an exact-string match against
`"[1]"` silently dropped the citation every time this happened. Extracting `\d+` from both the
stored marker and the model's returned marker before comparing makes resolution correct regardless
of whether the model returns `"1"`, `"[1]"`, or `" [1] "`. Verified directly: re-running the same
scenario after the fix consistently resolves the citation correctly across repeated calls.

## Answering only from context

Two separate mechanisms enforce "answer only from retrieved context, say so if insufficient":

1. **Prompt-level**: [prompt-builder.md](prompt-builder.md)'s system prompt already instructs the
   model to use only the given context and say so when it's insufficient — this generator sends
   that instruction through unmodified.
2. **Pre-flight short-circuit**: if `prompt.citations` is empty (nothing was retrieved at all),
   `generate()` returns a deterministic `GeneratedAnswer(sufficient_evidence=False, ...)` without
   making an API call — there's no context for the model to possibly answer from, so the outcome
   is already known and calling the API would just spend money to confirm it.

Beyond that, whether the *retrieved* context (when non-empty) is actually sufficient for a given
question is a judgment call left to the model itself via `sufficient_evidence`, verified directly
against a real, deliberately-irrelevant-context case (a photosynthesis chunk against a "capital of
France" question) — the model correctly returned `sufficient_evidence: false`.

## Verified behavior

Run directly against real OpenAI (gpt-4o-mini), three cases:

| Case | Context | Result |
|---|---|---|
| Relevant context | Fundamental Rights + DPSP chunks, matching question | Answered correctly, `sufficient_evidence=True`, cited `[1]` |
| Irrelevant context | A photosynthesis chunk, question about the capital of France | `sufficient_evidence=False`, no citations |
| No context | Empty chunk list | Deterministic canned answer, `sufficient_evidence=False`, no API call made |

## Dependencies

Reuses `openai` (already a dependency, see [embedding-service.md](embedding-service.md)) and
`rag/embeddings/retry.py`'s `retry_with_backoff` (already generic and dependency-free, shared
rather than duplicated) for the same retryable-error backoff behavior used by
`OpenAIEmbeddingService` — `RateLimitError`, `APIConnectionError`, `APITimeoutError`,
`InternalServerError` are retried; everything else (e.g. `AuthenticationError`) propagates
immediately.

## Known gaps / next steps

- Not wired into any pipeline or route yet — a caller today has to chain
  `HybridRetriever` → (optionally) `BM25Reranker` → `PromptBuilder` → `OpenAIAnswerGenerator`
  manually.
- Structured outputs require a model that supports `response_format=json_schema` (gpt-4o family
  and later) — an older or non-OpenAI model would need a different generator implementing the
  same `IAnswerGenerator` interface.
- No token-budget awareness — a very large `user_prompt` (many/long chunks) is sent as-is; there's
  no truncation here (see [prompt-builder.md](prompt-builder.md#known-gaps--next-steps)).
- No caching of identical (prompt → answer) calls, unlike the embedding service's cache.
