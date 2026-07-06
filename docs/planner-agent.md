# Planner Agent

Five SQLAlchemy models with one Alembic migration, a pure input validator, a deterministic
planning algorithm, per-table Postgres repositories, `PlannerService`, which chains generate →
save → return in one transaction, `PlannerPipeline`, which fronts that with validation (Validate
Input → Generate Plan → Save Draft → Return Draft), and five API endpoints under
`/api/v1/plans` covering creation, reads, and the approval lifecycle.

## Layers

| Layer | Path | Responsibility |
|---|---|---|
| Models | `backend/db/models/planner/{study_plan,daily_plan,weekly_plan,monthly_plan,plan_status}.py` | `study_plans`, `daily_plans`, `weekly_plans`, `monthly_plans`, `plan_status` tables |
| Migration | `backend/db/migrations/versions/c81eadb8ed7e_create_planner_agent_tables.py` | Creates all five tables |
| Input entity | `backend/domain/entities/study_plan_input.py` | `StudyPlanInput` — validated `exam_date`, `daily_hours`, `subjects` |
| Validator | `backend/agents/planner/validation/plan_input_validator.py` | `PlanInputValidator` — accept/normalize/reject rules |
| Exceptions | `backend/core/exceptions/planner.py` | `PlanValidationError` base; `PastExamDateError`, `InvalidStudyHoursError`, `EmptySubjectsError` |
| Schedule entities | `backend/domain/entities/study_schedule.py` | `PlannedDay`, `WeeklyMilestone`, `MonthlyMilestone`, `GeneratedStudyPlan`, day-type constants |
| Generator | `backend/agents/planner/planning/study_plan_generator.py` | `StudyPlanGenerator` — the planning algorithm |
| Plan entities | `backend/domain/entities/{study_plan,saved_study_plan}.py` | `StudyPlan` (persisted record, `PLAN_STATUS_ACTIVE`), `SavedStudyPlan{plan, schedule}` |
| Repository interfaces | `backend/domain/interfaces/{study_plan,daily_plan,weekly_plan,monthly_plan,plan_status}_repository.py` | One `I*Repository` per table |
| Repositories | `backend/repositories/postgres/{study_plan,daily_plan,weekly_plan,monthly_plan,plan_status}_repository.py` | `SqlAlchemy*Repository` implementations |
| Service | `backend/agents/planner/planner_service.py` | `PlannerService` — validate-input in, saved draft plan out |
| Approval | `backend/agents/planner/approval_service.py` | `ApprovalService` — approve / reject / regenerate lifecycle |
| Pipeline | `backend/agents/planner/planner_pipeline.py` | `PlannerPipeline` — Validate Input → Generate Plan → Save Draft → Return Draft |
| API | `backend/api/v1/{routes,schemas,dependencies}/plans.py` | Five endpoints under `/api/v1/plans` |
| Node | `backend/agents/planner/{node.py,models/state.py}` | `PlannerAgentNode`, `PlannerAgentState` — LangGraph-shaped node, no graph |

All models follow the codebase's established conventions: UUID primary keys, indexed
`ondelete="CASCADE"` foreign keys, `DateTime(timezone=True)` with `server_default=func.now()`
(plus `onupdate` for `updated_at`), JSONB for list-shaped payloads, and no `relationship()`
declarations — matching every existing model.

## Schema

```
users 1 -> N study_plans
             ├── 1 -> N monthly_plans   (unique per (study_plan_id, month_start))
             ├── 1 -> N weekly_plans    (unique per (study_plan_id, week_start))
             ├── 1 -> N daily_plans     (unique per (study_plan_id, plan_date))
             └── 1 -> N plan_status     (append-only status-change history)
```

| Table | Columns beyond id/timestamps |
|---|---|
| `study_plans` | `user_id` (FK→`users`), `exam_date` (Date), `daily_hours` (Float), `subjects` (JSONB list), `status` (String, default `active`), `created_at`, `updated_at` — the task's full field list lives here, on the parent |
| `monthly_plans` | `study_plan_id`, `month_start` (Date), `goals` (JSONB), `status` (default `pending`) |
| `weekly_plans` | `study_plan_id`, `week_start` (Date), `goals` (JSONB), `status` (default `pending`) |
| `daily_plans` | `study_plan_id`, `plan_date` (Date), `tasks` (JSONB), `status` (default `pending`) |
| `plan_status` | `study_plan_id`, `status`, `changed_at` — no `updated_at`, rows are never updated |

## Design decisions

- **`plan_status` is a status-change history table**, not a status lookup table:
  `study_plans.status` holds the current value; `plan_status` appends one row per transition
  recording how it got there. A lookup-table interpretation was rejected because this codebase
  represents status vocabularies as Python enums/strings (`DocumentStatus`,
  `test_attempts.status`), never as reference tables — a lookup table would be foreign to the
  schema. If the intended meaning was something else, only this one model needs reworking.
- **Flat hierarchy, not nested**: `daily_plans`/`weekly_plans`/`monthly_plans` each FK directly
  to `study_plans` rather than chaining monthly → weekly → daily. A plan shorter than a month
  needs no artificial parent rows, each granularity is independently queryable, and per-period
  uniqueness (`(study_plan_id, period_start)`) is still enforced per table.
- **`status` columns are `String(50)`**, following the `test_attempts.status` precedent rather
  than `documents`' Postgres enum — the value vocabulary (`active`/`pending`/...) belongs to the
  future Planner service, and strings keep this task free of business logic while avoiding a
  Postgres enum type migration when that vocabulary inevitably evolves.
- **`subjects`/`goals`/`tasks` are JSONB**: their internal shape (task items, goal text,
  per-subject weighting) is the plan-generation algorithm's concern, not the schema's — the same
  reasoning that gave `questions.options` JSONB in [test-agent.md](test-agent.md#database).

## Input validation

`PlanInputValidator.validate(exam_date, daily_hours, subjects) -> StudyPlanInput` — pure
validation, no plan generation, no database access. Rejections raise a specific exception per
reason (all subclassing `PlanValidationError`, so a future route can catch the family once —
same per-reason pattern as upload's exceptions in [file-upload.md](file-upload.md)):

| Rule | Behavior |
|---|---|
| Past exam date | `PastExamDateError` if `exam_date < date.today()`. **Today is allowed** — the spec rejects *past* dates, and a minimum-lead-time policy is a planning concern, not validation |
| Study hours | `InvalidStudyHoursError` if `<= 0` (zero per spec; negative is worse) or `> 24` (unsatisfiable regardless of algorithm) |
| Subjects | Stripped, deduplicated case-insensitively (first-seen casing wins, first-seen order — same policy as keyword extraction in [query-processing.md](query-processing.md)); `EmptySubjectsError` if nothing non-blank remains, so `["  ", ""]` is rejected as empty rather than smuggled through |

The returned `StudyPlanInput` is a frozen dataclass with a normalized `tuple[str, ...]` of
subjects — the shape a future plan-generation service consumes without revalidating. No domain
interface was added: like `StudyResponseFormatter`, this is a deterministic rule set, not a
swappable algorithm.

## Planning algorithm

`StudyPlanGenerator.generate(plan_input, start_date=today) -> GeneratedStudyPlan{daily_schedule,
weekly_milestones, monthly_milestones}` — pure arithmetic: no LLM, no calendar service, no
database access, no randomness. Input is the validator's `StudyPlanInput`, so the two stages
chain without revalidation.

- **Horizon**: `start_date` through the day before the exam — the exam day itself is never
  scheduled. An exam on `start_date` (allowed by validation) yields an empty plan rather than
  raising.
- **Weekly structure**: each 7-day block *relative to the plan's start* (not calendar weekdays —
  no calendar integration by design) is five study days, then one **revision day**, then one
  **mock test day**, at fixed positions 6 and 7. A trailing partial week keeps whichever
  positions exist, so a plan shorter than six days is all study days — there is no full week to
  reserve from.
- **Even workload**: study days rotate round-robin through the subjects in input order, so
  per-subject study-day counts never differ by more than one — guaranteed by construction, not
  by rebalancing. Every scheduled day carries the input's `daily_hours`; revision and mock test
  days have `subject=None` (whole-week revision / full-length test, not one subject's slot).
- **Weekly milestones**: one per 7-day block — week number, date range, subjects covered,
  revision/mock dates (`None` in a partial week), total study hours.
- **Monthly milestones**: plan days grouped by calendar month (`month_start` = first of month,
  matching `monthly_plans.month_start`) — subjects covered and total study hours per month.

The output entities (`PlannedDay`/`WeeklyMilestone`/`MonthlyMilestone`) are pipeline values;
`PlannerService` persists them into `daily_plans`/`weekly_plans`/`monthly_plans` — the same
`Chunk` vs `ChunkRecord` split as [metadata-storage.md](metadata-storage.md).

## Planner service

`PlannerService.create_plan(user_id, plan_input, start_date=today) -> SavedStudyPlan{plan,
schedule}` — receives an **already-validated** `StudyPlanInput` (it does not revalidate; the
validator is the caller's step), runs `StudyPlanGenerator`, and persists everything in one
transaction (`IUnitOfWork`):

1. `study_plans` row, created as **`draft`** — only `ApprovalService.approve()` makes a plan
   active (this superseded the original "no approval" design when the approval stage was built).
2. The initial `plan_status` history row (`draft`), so the append-only history is complete
   from birth rather than starting at the first *change*.
3. All `daily_plans` / `weekly_plans` / `monthly_plans` rows from the generated schedule.
   Dates inside JSONB payloads (`tasks`, `goals`) are ISO strings — JSONB can't hold date
   objects; the typed date columns (`plan_date`, `week_start`, `month_start`) stay real dates.

A failure anywhere rolls the whole transaction back — no partially-saved plan. The returned
`SavedStudyPlan` pairs the persisted parent row (with its generated id/timestamps) with the
in-memory schedule, so a caller can render the full plan without re-reading the period tables.

## Pipeline

`PlannerPipeline.run(user_id, exam_date, daily_hours, subjects, start_date=today) ->
SavedStudyPlan` — sequences the already-built stages, the same "purely sequential method calls,
no LangGraph" shape as `TestPipeline` ([test-agent.md](test-agent.md#pipeline)) and
`StudyAgentPipeline` ([study-agent.md](study-agent.md)):

```
Validate Input   (PlanInputValidator)          raw exam_date/daily_hours/subjects -> StudyPlanInput
  -> Generate Plan  }
  -> Save Draft     }  (PlannerService.create_plan — one call, one transaction)
  -> Return Draft   (SavedStudyPlan, plan.status == "draft")
```

- **Validation runs first, on raw inputs** — a `PlanValidationError` subclass raises before any
  plan is generated or any database row is touched. This closes the previously-documented gap
  where nothing chained `PlanInputValidator` in front of `PlannerService` (which deliberately
  does not revalidate).
- **Generate and Save are one call, not two** — `PlannerService.create_plan` already runs the
  generator and persists everything atomically; splitting them in the pipeline would re-open its
  transaction or duplicate its logic, the same reasoning as `TestPipeline`'s combined
  evaluate+store step.
- **No automatic approval, by construction** — the pipeline has no `ApprovalService`
  collaborator, so it structurally cannot promote the draft it just created; `approve()` remains
  a separate, explicit call by whoever reviews the draft.

Verified with fake repositories/unit-of-work (no Postgres): a messy 3-subject, 30-day input was
normalized, generated (30 daily rows), saved as `draft` with exactly one `plan_status` history
row and one commit, and returned as a draft with `update_status` never called; all four invalid
inputs (past date, zero hours, 25 hours, blank subjects) raised the right
`PlanValidationError` subclass before any repository or generator side effect; a simulated
insert failure rolled back and propagated without committing.

## Approval lifecycle

`ApprovalService` owns every status transition; the rules are strict — a disallowed action
raises `InvalidPlanTransitionError` rather than silently no-oping, and an unknown id raises
`PlanNotFoundError`:

```
            approve                reject
  draft ─────────────► active    draft ─────► rejected
    ▲                 (locked)                    │
    └────────────── regenerate ◄──────────────────┘
         (also allowed on draft; schedule rebuilt in place)
```

- **`approve(plan_id)`** — `draft → active`. The *only* path to `active` anywhere in the
  codebase.
- **`reject(plan_id)`** — `draft → rejected`.
- **`regenerate(plan_id, start_date=today)`** — allowed on `draft` or `rejected`: rebuilds the
  schedule **in place** from the plan's stored inputs (`exam_date`/`daily_hours`/`subjects`) —
  deletes the existing daily/weekly/monthly rows and inserts freshly generated ones,
  delete-then-recreate, the same reprocessing model as re-chunking a document
  ([metadata-storage.md](metadata-storage.md)). A rejected plan returns to `draft`; a draft
  stays `draft`. Returns a full `SavedStudyPlan` with the new schedule.
- An `active` plan is **locked**: it cannot be re-approved, rejected, or regenerated.
- Every transition appends a `plan_status` history row and commits in one transaction — a
  plan's full journey (`draft → rejected → draft → active`) is reconstructable from history.

Status vocabulary lives as constants in `domain/entities/study_plan.py`
(`PLAN_STATUS_DRAFT`/`ACTIVE`/`REJECTED`). No calendar integration and no MCP anywhere.

## API

Five endpoints under `/api/v1/plans`, all requiring a Bearer token (matching
[knowledge-base-api.md](knowledge-base-api.md)'s convention). Routes contain no business logic —
each one calls exactly one existing service/pipeline method and maps its exceptions to status
codes:

| Method | Path | Backs onto |
|---|---|---|
| POST | `/plans` | `PlannerPipeline.run()` — `user_id` comes from the authenticated user, never the request body; returns `201` with the **draft** plan plus full schedule |
| GET | `/plans/{plan_id}` | `IStudyPlanRepository.get_by_id` directly — too simple a lookup to justify a new service (same reasoning as the Test Agent's result endpoint) |
| POST | `/plans/{plan_id}/approve` | `ApprovalService.approve()` |
| POST | `/plans/{plan_id}/reject` | `ApprovalService.reject()` |
| POST | `/plans/{plan_id}/regenerate` | `ApprovalService.regenerate()` — returns the rebuilt schedule |

Error mapping: `PlanValidationError` (any subclass) → `422` on create; `PlanNotFoundError` →
`404`; `InvalidPlanTransitionError` → `409` (e.g. any action on a locked `active` plan). Create
and regenerate return a `SavedStudyPlanResponse` (`{plan, schedule}` mirroring `SavedStudyPlan`);
get/approve/reject return the plan row only.

`CreatePlanRequest` deliberately carries no validation constraints beyond types — acceptance
rules (past date, hour bounds, subject normalization) live only in `PlanInputValidator`, so there
aren't two competing definitions of a valid plan input. Approval is never automatic: `POST
/plans` returns a `draft`, and `active` is reachable only through the explicit approve endpoint.

## LangGraph node

`PlannerAgentNode` (`agents/planner/node.py`) is the node only — no graph, no `langgraph`
import, same posture as `TestAgentNode` ([test-agent.md](test-agent.md#langgraph-node)) and
[study-agent-state.md](study-agent-state.md): shaped to drop into a future graph with zero
changes.

- `PlannerAgentState` (`agents/planner/models/state.py`) is a plain `TypedDict`: required inputs
  `user_id`/`exam_date`/`daily_hours`/`subjects`, `NotRequired` `start_date`, and the
  `saved_plan` output. Unlike `TestAgentState` there is **no `action` discriminator** —
  `PlannerPipeline` exposes exactly one operation, so there's nothing to dispatch between;
  approve/reject stay outside the node (`ApprovalService`), so a graph can never approve a plan
  as a side effect of creating one.
- `PlannerAgentNode.__call__(state) -> dict` forwards the state's request fields to
  `PlannerPipeline.run()` and returns a **partial state update** (`{"saved_plan": ...}`) — the
  standard LangGraph updated-keys-only node contract. No business logic: validation failures
  (`PlanValidationError` subclasses) propagate unchanged.

Verified with the real pipeline over fake repositories: the node returned exactly the one
`saved_plan` key holding a draft `SavedStudyPlan` with an explicit `start_date` honored (14-day
horizon from that date); an omitted `start_date` fell through to the pipeline's today-default;
and a past `exam_date` propagated `PastExamDateError` through the node unchanged.

## Verified behavior

The API was driven end-to-end against the **live Postgres container** through the real app with
`httpx.AsyncClient` and zero dependency overrides — real JWT auth (register + login), the real
repository composition in `api/v1/dependencies/plans.py`, real transactions: `403` without a
token; create returned `201` draft with exactly 30 `daily_plans` / 5 `weekly_plans` /
2 `monthly_plans` / 1 `plan_status` rows confirmed by SQL; invalid input returned `422` with
nothing persisted; get returned `200` (unknown id `404`); approve persisted `active` and the
locked plan returned `409` for all three lifecycle actions; a second plan ran
reject → regenerate (30 daily rows **replaced**, not appended) → approve, with its `plan_status`
history reading back as exactly `draft, rejected, draft, active`; cleanup cascade-removed every
child row.

`ApprovalService` was run end-to-end against the live Postgres container across the full
lifecycle: created-as-draft confirmed; `approve` moved draft → active; re-approving, rejecting,
or regenerating the active plan all raised `InvalidPlanTransitionError`; a second plan went
draft → rejected → regenerate (30 daily rows **replaced** by 16 under a shorter horizon, not
appended) → back to draft → approved; its `plan_status` history read back as exactly
`draft, rejected, draft, active`; unknown ids raised `PlanNotFoundError`.

`PlannerService` was run end-to-end against the live Postgres container: validator → generator →
save for a 30-day, 3-subject plan produced exactly 1 `study_plans` row (`draft` since the
approval stage landed; originally verified as `active`), 30 `daily_plans`, 5 `weekly_plans`,
2 `monthly_plans`, and 1 `plan_status` row — read back with plain SQL, including revision/mock
task types at the right dates inside the JSONB payloads — and deleting the plan cascade-removed
every child row.

`StudyPlanGenerator` was exercised on a 30-day, 3-subject plan: 22 study / 4 revision / 4 mock
days with revision+mock at fixed positions in every full week; subject distribution 8/7/7 (max
spread 1); last scheduled day = exam − 1; five weekly milestones (the 2-day partial fifth week
correctly study-only with no revision/mock); July/August monthly milestones summing to exactly
22 × daily_hours. Edge cases: a 4-day plan is all study days; exam on the start date returns an
empty plan without raising.

`PlanInputValidator` was exercised across nine cases: valid input with messy subjects
(whitespace, case-duplicate, blank entries → normalized 3-subject tuple), past date rejected,
today accepted, zero/negative/25-hour values rejected, empty and whitespace-only subject lists
rejected, and the exception-family catch.

Migration `c81eadb8ed7e` was generated by a real `alembic revision --autogenerate` (models
registered in `db/migrations/env.py` first) and exercised against the live Postgres container:
`upgrade` applied cleanly; all five tables and all five CASCADE foreign keys confirmed via
`information_schema`; `downgrade`/re-`upgrade` cycle ran cleanly; a final autogenerate drift
check produced an empty migration (deleted after confirming), so the models and database match
exactly.

## Known gaps / next steps

- No ownership check on read/lifecycle endpoints — any authenticated user can get, approve,
  reject, or regenerate any plan by id (same documented gap as the Test Agent's result/analytics
  endpoints); an admin-only or owner-only rule on approval is a policy decision not yet made.
- `GET /plans/{plan_id}` returns the plan row only, not the stored schedule — reads beyond
  `get_by_id` don't exist on the period repositories yet, so the full schedule is only available
  in the create/regenerate response.
- "Past" is judged against the server's local `date.today()`, with no user-timezone awareness.
- No listing/progress side: no repository method lists a user's plans or marks a daily plan
  completed — reads beyond `get_by_id` don't exist yet. `IDailyPlanRepository` did gain one read
  method, `list_by_study_plan_id` (see [planner-calendar-integration.md](planner-calendar-integration.md)),
  but only for one plan's own daily rows, not a cross-plan listing.
- Multiple active plans per user are allowed — no uniqueness rule or supersede logic.
- Approval carries no reviewer identity or reason — `plan_status` records what changed and
  when, not who or why; regeneration always reuses the stored inputs (changing
  exam date/hours/subjects means creating a new plan, not regenerating).
- Workload is even by *day count*, not by syllabus size — subjects with more material get the
  same rotation share; weighting needs per-subject inputs the schema doesn't carry yet.
- Weeks are start-relative 7-day blocks, not calendar weeks — revision doesn't land on a
  weekend unless the plan happens to start on a Monday.
- The final partial week has no revision/mock reservation — a smarter tail (e.g. forcing the
  last pre-exam days into revision) is a deliberate future refinement.
- Status vocabularies are unconstrained strings at the schema level — the draft/active/rejected
  vocabulary is enforced by `ApprovalService`'s transition rules, not by the database.
