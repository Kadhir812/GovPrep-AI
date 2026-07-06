# Observability — Prometheus Metrics + Grafana Dashboards

Prometheus metrics for the FastAPI app, the Agentic RAG stack, the Study Agent, and the Test
Agent, exposed at `/metrics` and visualized through three auto-provisioned Grafana dashboards.
Every metric is added by a **decorator wrapped around the existing collaborator at its
dependency-injection composition root** — no pipeline, service, or route file's business logic was
changed to add a single metric; see "Instrumentation design" below.

## Flow

```
FastAPI app (uvicorn, host machine, :8000)
  -> GET /metrics                          (core/metrics.py: setup_metrics())
       |
       v
Prometheus (docker container, :9090)        scrapes host.docker.internal:8000/metrics every 15s
  -> job "fastapi"                          infra/docker/prometheus/prometheus.yml
       |
       v
Grafana (docker container, :3000)           datasource "Prometheus" -> http://prometheus:9090
  -> Agentic RAG / Study Agent / Test Agent  auto-provisioned dashboards, folder "GenAI Agents"
```

The backend is **not** a compose service (it runs locally via `uvicorn main:app`, port 8000 — see
[backend-live-verification.md](backend-live-verification.md)); Prometheus reaches it via
`host.docker.internal`, which needs `extra_hosts: host.docker.internal:host-gateway` on the
`prometheus` service for portability beyond Docker Desktop.

## Layers

| Concern | Path | Key types |
|---|---|---|
| HTTP-level metrics + `/metrics` endpoint | `backend/core/metrics.py` | `setup_metrics(app)` — request count/latency middleware, `GET /metrics` |
| Agentic RAG metric definitions | `backend/core/rag_metrics.py` | 8 metrics, see below |
| Study Agent metric definitions | `backend/core/study_metrics.py` | 6 metrics + `record_confidence()` |
| Test Agent metric definitions | `backend/core/test_metrics.py` | 7 metrics + `record_score()` |
| RAG/Study instrumentation decorators | `backend/rag/instrumentation/` | `InstrumentedVectorIndex`, `InstrumentedKeywordIndex`, `InstrumentedReranker`, `InstrumentedAnswerGenerator`, `InstrumentedStudyAgentPipeline` |
| Test Agent instrumentation decorators | `backend/agents/testmc/instrumentation/` | `InstrumentedTestGeneratorService`, `InstrumentedEvaluationService` |
| Composition roots (wiring) | `backend/api/v1/dependencies/{study,tests}.py` | wrap the real collaborators in the decorators above before constructing the pipeline/service |
| Prometheus | `infra/docker/prometheus/prometheus.yml`, `infra/docker/docker-compose.yml` | scrape config, container |
| Grafana provisioning | `infra/docker/grafana/provisioning/{datasources,dashboards}/`, `infra/docker/grafana/dashboards/*.json` | datasource + dashboard-provider YAML, 3 dashboard JSON files |

## Metrics reference

### Agentic RAG (`core/rag_metrics.py`)

| Metric | Type | Meaning |
|---|---|---|
| `rag_queries_total` | Counter | One Agentic RAG query handled by the Study Agent pipeline |
| `rag_query_latency_seconds` | Histogram | End-to-end latency, query processing through answer generation |
| `rag_bm25_latency_seconds` | Histogram | BM25 keyword search stage latency |
| `rag_vector_search_latency_seconds` | Histogram | ChromaDB vector search stage latency |
| `rag_reranker_latency_seconds` | Histogram | Reranking stage latency |
| `rag_llm_latency_seconds` | Histogram | LLM answer-generation stage latency |
| `rag_chunks_retrieved` | Gauge | Chunk count returned by the most recent reranking pass |
| `rag_grounding_failures_total` | Counter | Answers where the model reported `sufficient_evidence: false` |

### Study Agent (`core/study_metrics.py`)

| Metric | Type | Meaning |
|---|---|---|
| `study_requests_total` | Counter | Study Agent requests received |
| `study_success_total` | Counter | Requests that completed without raising |
| `study_failure_total` | Counter | Requests that raised (any exception) |
| `study_agent_latency_seconds` | Histogram | End-to-end request latency (success and failure both timed) |
| `study_average_confidence` | Gauge | Running mean of `confidence_score` across successful answers — see note below |
| `study_citations_per_answer` | Histogram | Citation count per successful answer (buckets `0,1,2,3,5,8,13,21`) |

### Test Agent (`core/test_metrics.py`)

| Metric | Type | Meaning |
|---|---|---|
| `tests_generated_total` | Counter | Tests successfully generated |
| `tests_submitted_total` | Counter | Submissions successfully evaluated |
| `average_test_score` | Gauge | Running mean of `percentage` across evaluated attempts — see note below |
| `mcqs_generated_total` | Counter | Total MCQs generated, incremented by question count per test |
| `test_generation_latency_seconds` | Histogram | Generation latency (success **and** failure both timed) |
| `test_evaluation_latency_seconds` | Histogram | Evaluation latency (success and failure both timed) |
| `difficulty_breakdown` | Gauge, labeled `difficulty` | Test count generated per difficulty level |

**Running-average gauges**: `study_average_confidence` and `average_test_score` are `Gauge`s
updated via `record_confidence()` / `record_score()`, which accumulate an in-process sum/count and
`.set()` the mean — not the raw per-request value. A `Gauge` can only hold its last `.set()`
sample, so setting it to the raw score each time would just show the *latest* answer's confidence,
not a true average. The tradeoff: this average resets to empty on process restart (it's an
in-memory accumulator, not derived from Prometheus's own stored series).

**`difficulty_breakdown` is a `Gauge`, not a `Counter`**: `prometheus_client` auto-suffixes
`Counter` names that don't already end in `_total` (it would have become
`difficulty_breakdown_total`), which doesn't match the name as specified. `Gauge.inc()` per
`difficulty` label gives the exact requested metric name while still behaving as a monotonic count
in practice (nothing calls `.dec()` on it).

## Instrumentation design

Every decorator wraps an existing interface (`IVectorIndex`, `IKeywordIndex`, `IReranker`,
`IAnswerGenerator`) or concrete pipeline/service (`StudyAgentPipeline`, `TestGeneratorService`,
`EvaluationService`) and delegates every call through unchanged — timing it and/or inspecting the
return value for metrics, never altering behavior or re-raising anything but the original
exception. They're constructed only at the DI composition root
(`get_study_agent_pipeline`/`get_test_generator_service`/`get_evaluation_service` in
`api/v1/dependencies/`), wrapping the real collaborator right before it's handed to the
pipeline/service/route — so `hybrid_retriever.py`, `bm25_index.py`, `vector_index.py`,
`bm25_reranker.py`, `openai_answer_generator.py`, `test_generator_service.py`,
`evaluation_service.py`, `study_agent_pipeline.py`, and every route handler remain byte-for-byte
what they were before instrumentation was added.

Latency is always recorded in a `finally` block (so both success and failure are timed); the
success-only counters/gauges (`*_success_total`, `*_generated_total`, confidence/score averages,
citation/difficulty metrics) are only touched after the wrapped call returns normally — any
exception is re-raised unchanged after latency is recorded, incrementing only the matching
`*_failure_total` counter where one exists.

## Docker Compose stack

`infra/docker/docker-compose.yml` adds two services on top of the existing `postgres`:

- **`prometheus`** (`prom/prometheus:latest`, port 9090) — mounts
  `infra/docker/prometheus/prometheus.yml` (scrapes `host.docker.internal:8000/metrics` every 15s,
  job name `fastapi`); `extra_hosts: host.docker.internal:host-gateway` for portability beyond
  Docker Desktop.
- **`grafana`** (`grafana/grafana:latest`, port 3000) — data persisted via the named volume
  `genai_grafana_data` mounted at `/var/lib/grafana`; provisioning mounted read-only from
  `infra/docker/grafana/provisioning/` (`/etc/grafana/provisioning`) and
  `infra/docker/grafana/dashboards/` (`/etc/grafana/dashboards`, deliberately **not** nested under
  `/var/lib/grafana` to avoid any interaction with the persisted-data volume mount).

Grafana admin credentials are set via `GF_SECURITY_ADMIN_USER`/`GF_SECURITY_ADMIN_PASSWORD`
environment variables (matching the existing hardcoded-credentials style of the `postgres`
service in this file) — only applied on first boot of an empty `genai_grafana_data` volume; a
password changed later via the Grafana UI is **not** overwritten by these env vars on container
recreation.

## Grafana provisioning

- **Datasource** (`infra/docker/grafana/provisioning/datasources/prometheus.yml`) — one
  Prometheus datasource, fixed `uid: prometheus`, `url: http://prometheus:9090` (Docker Compose
  service-name DNS), `isDefault: true`. Dashboards reference this `uid` directly, so no manual
  "add data source" step and no dashboard input-variable prompt on import.
- **Dashboard provider** (`infra/docker/grafana/provisioning/dashboards/dashboards.yml`) — a
  `type: file` provider watching `/etc/grafana/dashboards`, `updateIntervalSeconds: 30`, filed
  under the "GenAI Agents" folder.
- **Dashboards** (`infra/docker/grafana/dashboards/*.json`), 7 panels each:
  - **`agentic-rag.json`** — total queries, grounding failures, chunks retrieved (last), query
    latency p50/p95, per-stage latency p95 (BM25/vector/reranker/LLM), query rate, grounding-
    failure rate.
  - **`study-agent.json`** — total/success/failure requests, average confidence, request latency
    p50/p95, success-vs-failure rate, citations-per-answer p50/p95.
  - **`test-agent.json`** — tests generated/submitted, MCQs generated, average score, generation/
    evaluation latency p95, difficulty breakdown (bar gauge).

## API

`GET /metrics` (`core/metrics.py`) — no authentication (matches Prometheus's own scrape
expectations); returns `generate_latest()` in the standard Prometheus text exposition format.
Registered directly on the app in `main.py` via `setup_metrics(app)`, alongside the existing HTTP
request-count/latency middleware.

## Verified behavior

Full stack brought up and driven with real HTTP requests (`uvicorn main:app` + `docker compose up
prometheus grafana`), not just config validation:

- `GET /metrics` → `200`, all 21 custom metrics present alongside the default `prometheus_client`
  process/GC metrics.
- Prometheus target `host.docker.internal:8000` reports `health: up` with no scrape error.
- Grafana's Prometheus datasource health check returns `"status":"OK"`.
- All three dashboards provision with zero errors (`"finished to provision dashboards"` in
  Grafana's logs) and load with all 7 panels intact via the Grafana API.
- A real Study Agent query, Test Agent generation, and Test Agent submission were run against the
  live app (real Postgres, one pre-existing ingested document, real OpenAI/Groq/Gemini keys); every
  metric moved by the expected delta, matching the actual API response values (e.g.
  `study_average_confidence` landed at exactly the `confidence` field returned by `/study/query`;
  `average_test_score` landed at exactly the `percentage` field returned by `/tests/{id}/submit`).
  Prometheus itself (not just `/metrics`) was confirmed to have scraped these post-request values.
- Confirmed the failure-path design works as intended: a Test Agent generation call that raised
  (see below) still recorded `test_generation_latency_seconds`, while `tests_generated_total`
  correctly stayed at `0` for that attempt.

### Incidental finding: OpenAI provider currently failing (not a metrics defect)

During the live verification, every OpenAI call (embeddings, Study Agent answer generation, Test
Agent MCQ generation) failed and fell back to Gemini/Groq — consistent with the `insufficient_quota`
gap already documented in [backend-live-verification.md](backend-live-verification.md#blocked-llmembedding-provider-credits-external-not-a-code-defect).
One MCQ generation attempt failed entirely (`groq.BadRequestError: json_validate_failed` — Groq
returned malformed JSON for the MCQ schema, and there was no working primary left to retry against
once OpenAI failed too); a retry immediately after succeeded. Both outcomes are pre-existing
provider/prompt reliability characteristics, not something the metrics or instrumentation layers
caused or should mask — the failed attempt is exactly the kind of event
`test_generation_latency_seconds` + (if it existed) a hypothetical `test_generation_failures_total`
would want to surface.

## Known gaps / next steps

- **No alerting rules** — Prometheus is scrape-only; no `alerting` provisioning, no Alertmanager.
- **Prometheus has no persistent volume** — by design for this stage (only Grafana's data was
  asked to be persisted); a `docker compose down` without `-v` keeps Grafana's dashboards/settings
  but Prometheus's TSDB is only as durable as the container's writable layer.
- **No generation/evaluation failure counters** — `study_failure_total` exists for the Study
  Agent, but the Test Agent only has latency histograms (which still time failed attempts) and no
  equivalent `tests_generation_failures_total`/`tests_evaluation_failures_total`; a failed
  generation is currently only visible as a latency-histogram observation with no matching
  `tests_generated_total` increment, not a dedicated counter.
- **`study_average_confidence` / `average_test_score` are process-local running averages** — they
  reset on restart and aren't recomputable from Prometheus's stored time series the way a
  Histogram's quantiles are; a future pass could replace them with Histograms and compute the mean
  in PromQL (`rate(_sum)/rate(_count)`) instead, trading "instant single-number average" for
  "restart-safe and windowable."
- **Grafana admin credentials** are the hardcoded `docker-compose.yml` default only until the UI
  changes them (as already happened once during this work) — not provisioned/rotated, and not
  tied to any secrets manager.
- **No combined "system overview" dashboard** — the three dashboards are per-agent only; nothing
  currently correlates, e.g., RAG stage latency against Study Agent end-to-end latency on one
  screen.
