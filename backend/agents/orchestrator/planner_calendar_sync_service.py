import dataclasses
import uuid
from datetime import date, datetime, time, timedelta, timezone

from agents.planner.approval_service import ApprovalService
from core.exceptions.google_calendar import (
    CalendarEventNotFoundError,
    GoogleCalendarApiError,
    GoogleCalendarNotConnectedError,
)
from core.exceptions.planner import InvalidPlanTransitionError, PlanNotFoundError
from domain.entities.calendar_event import CalendarEvent
from domain.entities.plan_calendar_sync_result import PlanCalendarSyncResult
from domain.entities.study_plan import PLAN_STATUS_ACTIVE, PLAN_STATUS_DRAFT, StudyPlan
from domain.entities.study_schedule import DAY_TYPE_MOCK_TEST, DAY_TYPE_REVISION, DAY_TYPE_STUDY
from domain.interfaces.daily_plan_repository import IDailyPlanRepository
from domain.interfaces.planner_calendar_event_repository import IPlannerCalendarEventRepository
from domain.interfaces.study_plan_repository import IStudyPlanRepository
from mcp.google_calendar.calendar_service import GoogleCalendarService

# The Planner has never produced a time-of-day (PlannedDay only carries
# plan_date + hours, see planner-agent.md) - a fixed daily start is the only
# way to give the Calendar service the timed-event shape it requires (see
# google-calendar-events.md's "timed events only" scope). Fixed to UTC
# rather than a per-user IANA zone: this environment's Python has no tzdata
# installed, and building a datetime whose offset silently disagrees with a
# declared zone label would be a worse, quieter bug than always using UTC -
# a documented gap, not a shortcut taken silently.
DEFAULT_TASK_START_HOUR = 9
EVENT_TIMEZONE = "UTC"


def _build_summary(task: dict) -> str:
    day_type = task.get("type")
    subject = task.get("subject")
    if day_type == DAY_TYPE_STUDY and subject:
        return f"Study: {subject}"
    if day_type == DAY_TYPE_REVISION:
        return "Revision"
    if day_type == DAY_TYPE_MOCK_TEST:
        return "Mock Test"
    return subject or "Study Task"


def _build_event(plan_date: date, task: dict) -> CalendarEvent:
    start = datetime.combine(plan_date, time(DEFAULT_TASK_START_HOUR, 0), tzinfo=timezone.utc)
    end = start + timedelta(hours=task.get("hours") or 0.0)
    return CalendarEvent(summary=_build_summary(task), start=start, end=end, timezone=EVENT_TIMEZONE)


class PlannerCalendarSyncService:
    """Integrates the Planner with Google Calendar: after a plan is
    approved, creates one calendar event per study task, and can update or
    delete those events later. Composes already-built, mutually-unaware
    stages rather than modifying any of them - ApprovalService's own
    docstring says "no calendar integration and no MCP anywhere in this
    service" and stays true, and GoogleCalendarService has no idea a
    Planner exists (see google-calendar-events.md's "No Planner
    integration" scope for that class). This class is the one place that
    knows about both, the same composition-lives-in-one-place pattern as
    RagPipeline over retrieval/prompt/answer/citation stages - none of
    which know about each other either.

    No Recall: nothing here imports agents/recall or writes to any recall
    table. A revision day becoming a recall-schedule entry is a
    deliberately separate integration this class does not make. The
    create-or-update-or-delete shape below was arrived at independently
    for the Planner's own task-per-day model, not by importing or copying
    RecallCalendarSyncService's code.

    Three public methods: `approve_and_sync(plan_id)` (approve then sync -
    what `POST /calendar/sync/plan/{plan_id}` calls), `sync_events(plan)`
    (create-or-update only, given an already-approved plan - what the
    Planner Graph's `calendar_sync` node calls after its own
    `approval_check` node already approved), and `delete_events(plan_id)`
    (remove every event this plan has ever synced). `approve_and_sync` is
    implemented as exactly `approve()` then `sync_events()` in sequence;
    behavior is unchanged from before the split.

    Reuses OAuth end-to-end: every event is created/updated/deleted via
    GoogleCalendarService, which itself reuses
    GoogleCalendarAuthService.get_valid_access_token() (see
    google-calendar-auth.md) - this class never touches a token, the OAuth
    client, or the token repository."""

    def __init__(
        self,
        approval_service: ApprovalService,
        daily_plan_repository: IDailyPlanRepository,
        planner_calendar_event_repository: IPlannerCalendarEventRepository,
        calendar_service: GoogleCalendarService,
        study_plan_repository: IStudyPlanRepository,
    ) -> None:
        self._approval_service = approval_service
        self._daily_plan_repository = daily_plan_repository
        self._planner_calendar_event_repository = planner_calendar_event_repository
        self._calendar_service = calendar_service
        self._study_plan_repository = study_plan_repository

    async def approve_and_sync(self, plan_id: uuid.UUID) -> PlanCalendarSyncResult:
        """Approve (if needed) -> Create Calendar Events. A plan reaching
        this call already `active` - e.g. approved directly on the Plans
        page before ever visiting Calendar - is not an error: approval is
        idempotent from this method's perspective, so an already-active
        plan just runs sync_events() on its own, the same "second half of
        approve_and_sync" path callers who approve separately already use
        (see sync_events's docstring). Only a `rejected` plan still raises
        InvalidPlanTransitionError - that genuinely requires a regenerate
        back to draft first, which this method does not do on a caller's
        behalf. Approval (when it does run) commits on its own
        (ApprovalService._transition) before any calendar call is made, so
        a calendar-side failure can never roll back an approval that's
        already durable - the same Postgres-commits-first,
        external-side-effect-is-best-effort-after ordering as
        DocumentIngestionPipeline's vector cleanup and the Knowledge Base
        API's delete flow. PlanNotFoundError propagates unchanged."""
        plan = await self._study_plan_repository.get_by_id(plan_id)
        if plan is None:
            raise PlanNotFoundError(f"Study plan {plan_id} not found")

        if plan.status == PLAN_STATUS_ACTIVE:
            return await self.sync_events(plan)

        if plan.status != PLAN_STATUS_DRAFT:
            raise InvalidPlanTransitionError(
                f"Cannot sync plan {plan_id}: status is {plan.status!r}, requires 'draft' or 'active'"
            )

        plan = await self._approval_service.approve(plan_id)
        return await self.sync_events(plan)

    async def sync_events(self, plan: StudyPlan) -> PlanCalendarSyncResult:
        """Create-or-Update Calendar Events, given an already-approved
        plan - the second half of approve_and_sync, split out for callers
        that perform approval themselves as a separate step (e.g. the
        Planner Graph's `approval_check` node before its own
        `calendar_sync` node, see graphs/planner_graph.py) and must not
        call approve() twice: ApprovalService.approve() is not idempotent
        and raises InvalidPlanTransitionError on a plan that's already
        active.

        Create-or-update is keyed on this integration's own
        `planner_calendar_events` bookkeeping, one row per
        `(daily_plan_id, task_index)` - never on searching Google
        Calendar: no existing row means "never synced before" -> create;
        an existing row means "already has an event" -> update it in
        place (self-healing to create if the linked event 404s, the same
        posture RecallCalendarSyncService independently arrived at for
        its own create-or-update). Calling this twice for the same
        (unchanged) daily_plan rows updates the same events rather than
        creating duplicates - a genuine idempotency win over the
        create-only behavior this method used to have.

        Per-task Google API failures (GoogleCalendarApiError) are counted,
        not raised - one bad task doesn't abort the rest, matching
        TestGeneratorService's malformed-question handling. A user who
        hasn't connected Google Calendar at all makes every task fail
        identically, so GoogleCalendarNotConnectedError is raised on the
        first occurrence rather than silently producing an all-zero
        result."""
        daily_plans = await self._daily_plan_repository.list_by_study_plan_id(plan.id)

        synced_events: list[CalendarEvent] = []
        failed_task_count = 0
        for daily_plan in daily_plans:
            for task_index, task in enumerate(daily_plan.tasks):
                event = _build_event(daily_plan.plan_date, task)
                try:
                    calendar_event = await self._sync_one_task(plan, daily_plan.id, task_index, event)
                    synced_events.append(calendar_event)
                except GoogleCalendarNotConnectedError:
                    raise
                except GoogleCalendarApiError:
                    failed_task_count += 1

        return PlanCalendarSyncResult(
            plan=plan, created_events=tuple(synced_events), failed_task_count=failed_task_count
        )

    async def _sync_one_task(
        self, plan: StudyPlan, daily_plan_id: uuid.UUID, task_index: int, event: CalendarEvent
    ) -> CalendarEvent:
        existing = await self._planner_calendar_event_repository.get_by_daily_plan_and_task(daily_plan_id, task_index)

        if existing is None:
            calendar_event = await self._calendar_service.create_event(plan.user_id, event)
            await self._planner_calendar_event_repository.create(
                study_plan_id=plan.id,
                daily_plan_id=daily_plan_id,
                task_index=task_index,
                user_id=plan.user_id,
                calendar_event_id=calendar_event.id,
            )
            return calendar_event

        try:
            calendar_event = await self._calendar_service.update_event(
                plan.user_id, existing.calendar_event_id, event
            )
        except CalendarEventNotFoundError:
            calendar_event = await self._calendar_service.create_event(plan.user_id, event)

        await self._planner_calendar_event_repository.update(
            dataclasses.replace(existing, calendar_event_id=calendar_event.id)
        )
        return calendar_event

    async def delete_events(self, plan_id: uuid.UUID) -> int:
        """Delete every Google Calendar event this plan has ever synced,
        and clear this integration's own bookkeeping. An explicit "unsync"
        step a caller runs on its own - e.g. immediately before
        ApprovalService.regenerate() replaces every daily_plan row, after
        which the old `daily_plan_id`s these events were keyed to no
        longer resolve to anything (regenerate is not called by this
        method; that coupling belongs to the caller, not this class - the
        same "compose, don't merge" boundary approve_and_sync already
        keeps with ApprovalService.approve()).

        Returns how many events were deleted. A per-row
        CalendarEventNotFoundError (the event was already gone on
        Google's side) is swallowed rather than raised - the caller's
        goal, "this plan has no lingering calendar events," is already
        true in that case."""
        mappings = await self._planner_calendar_event_repository.list_by_study_plan_id(plan_id)
        for mapping in mappings:
            try:
                await self._calendar_service.delete_event(mapping.user_id, mapping.calendar_event_id)
            except CalendarEventNotFoundError:
                pass

        await self._planner_calendar_event_repository.delete_by_study_plan_id(plan_id)
        return len(mappings)
