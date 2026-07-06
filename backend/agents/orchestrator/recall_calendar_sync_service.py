import dataclasses
import uuid
from datetime import date, datetime, time, timedelta, timezone

from agents.recall.recall_pipeline import RecallPipeline
from core.exceptions.google_calendar import CalendarEventNotFoundError
from domain.entities.calendar_event import CalendarEvent
from domain.entities.recall_calendar_sync_result import RecallCalendarSyncResult
from domain.entities.recall_pipeline_result import RecallPipelineResult
from domain.interfaces.recall_calendar_event_repository import IRecallCalendarEventRepository
from mcp.google_calendar.calendar_service import GoogleCalendarService

# The Recall Agent has never produced a time-of-day (RecallRecommendation
# only carries next_revision_date, a date - see recall-algorithm.md) and
# GoogleCalendarService only accepts timed events (google-calendar-events.md's
# "timed events only" scope), so a fixed daily start is the only way to
# satisfy that shape - same fixed-UTC reasoning as
# planner_calendar_sync_service.py (this environment has no tzdata
# installed, so a per-user IANA zone would silently mismatch its own
# offset). Duration is a reasoned default, not derived from anything -
# RecallRecommendation carries no duration signal at all.
DEFAULT_REVISION_START_HOUR = 9
DEFAULT_REVISION_DURATION_HOURS = 1.0
EVENT_TIMEZONE = "UTC"


def _build_event(topic_id: str, next_revision: date) -> CalendarEvent:
    start = datetime.combine(next_revision, time(DEFAULT_REVISION_START_HOUR, 0), tzinfo=timezone.utc)
    end = start + timedelta(hours=DEFAULT_REVISION_DURATION_HOURS)
    return CalendarEvent(summary=f"Revise: {topic_id}", start=start, end=end, timezone=EVENT_TIMEZONE)


class RecallCalendarSyncService:
    """Integrates the Recall Agent with Google Calendar: after a recall
    schedule is (re)generated, creates or updates one calendar event
    representing the topic's next revision date. Composes two already-built,
    mutually-unaware stages rather than modifying either -
    `RecallPipeline`/`RecallService` know nothing about calendars, and
    `GoogleCalendarService` knows nothing about recall - the same
    composition-lives-in-one-place pattern as `PlannerCalendarSyncService`
    (see planner-calendar-integration.md), this class's sibling in
    `agents/orchestrator/`.

    Do not calculate recall: this class never imports
    ForgettingTrendService, RecallIntervalCalculator, or RecallService
    directly - `RecallPipeline.run()` is called as one opaque black box and
    its `recommendation`/`schedule` are used exactly as returned. Every
    "generate" here **is** `RecallPipeline.run()`; nothing here
    re-derives, adjusts, or second-guesses a forgetting score, a trend, or
    an interval.

    Reuses OAuth end-to-end via `GoogleCalendarService.create_event()`/
    `.update_event()`, which themselves reuse
    `GoogleCalendarAuthService.get_valid_access_token()` - this class never
    touches a token, the OAuth client, or the token repository.

    Three public methods: `generate_and_sync(user_id, topic_id, ...)`
    (generate then sync - what `POST /calendar/sync/recall` calls),
    `sync_event(recall_result)` (sync only, given an already-computed
    result - what the Recall Graph's `calendar_sync` node calls after its
    own `recall_service` node already ran the pipeline), and
    `delete_event(user_id, topic_id)` (remove this topic's revision event
    and its mapping row - a caller's explicit "stop reminding me about
    this topic" step; nothing in this codebase calls it automatically).
    `generate_and_sync` is implemented as exactly `sync_event` preceded by
    a pipeline run; behavior is unchanged from before that split."""

    def __init__(
        self,
        recall_pipeline: RecallPipeline,
        recall_calendar_event_repository: IRecallCalendarEventRepository,
        calendar_service: GoogleCalendarService,
    ) -> None:
        self._recall_pipeline = recall_pipeline
        self._recall_calendar_event_repository = recall_calendar_event_repository
        self._calendar_service = calendar_service

    async def generate_and_sync(
        self, user_id: uuid.UUID, topic_id: str, reference_date: date | None = None
    ) -> RecallCalendarSyncResult:
        """Generate (RecallPipeline.run(), unchanged) -> Create or Update
        Revision Event. `InsufficientRecallHistoryError` from the pipeline
        itself propagates before any calendar call is attempted, same as
        `GoogleCalendarNotConnectedError` propagating from the calendar
        call before any `recall_calendar_events` row is written - neither
        failure leaves a half-written mapping row behind.

        Unchanged behavior - now just `RecallPipeline.run()` followed by
        `sync_event()` (see below), split apart so a caller that already
        holds a computed `RecallPipelineResult` (e.g. the Recall Graph's
        `calendar_sync` node after its own `recall_service` node already
        ran the pipeline, see graphs/recall_graph.py) can sync without
        running the pipeline a second time."""
        recall_result = await self._recall_pipeline.run(user_id, topic_id, reference_date)
        return await self.sync_event(recall_result)

    async def sync_event(self, recall_result: RecallPipelineResult) -> RecallCalendarSyncResult:
        """Create or Update Revision Event only, given an already-computed
        `RecallPipelineResult` - the second half of `generate_and_sync`,
        split out for callers that run the pipeline themselves as a
        separate step. `user_id`/`topic_id` come from `recall_result.
        schedule` rather than being passed again, since the schedule
        already carries both.

        Create-or-update is keyed on `recall_calendar_events`, this
        integration's own bookkeeping (see
        recall-calendar-integration.md), not on searching Google Calendar:
        no existing row means "never synced before" -> create; an existing
        row means "already has an event" -> update that event's date in
        place. If the linked event was deleted on Google's side out of
        band, the update 404s and this self-heals by creating a fresh
        event rather than propagating a confusing not-found for what
        should be a transparent create-or-update operation."""
        schedule = recall_result.schedule
        user_id, topic_id = schedule.user_id, schedule.topic_id
        event = _build_event(topic_id, schedule.next_revision)

        existing = await self._recall_calendar_event_repository.get_by_user_and_topic(user_id, topic_id)
        if existing is None:
            calendar_event = await self._calendar_service.create_event(user_id, event)
            await self._recall_calendar_event_repository.create(user_id, topic_id, calendar_event.id)
            return RecallCalendarSyncResult(recall_result=recall_result, calendar_event=calendar_event, created=True)

        try:
            calendar_event = await self._calendar_service.update_event(user_id, existing.calendar_event_id, event)
            created = False
        except CalendarEventNotFoundError:
            calendar_event = await self._calendar_service.create_event(user_id, event)
            created = True

        await self._recall_calendar_event_repository.update(
            dataclasses.replace(existing, calendar_event_id=calendar_event.id)
        )
        return RecallCalendarSyncResult(recall_result=recall_result, calendar_event=calendar_event, created=created)

    async def delete_event(self, user_id: uuid.UUID, topic_id: str) -> bool:
        """Delete this topic's revision calendar event and clear the
        mapping row. Returns False - a no-op, not an error - if this
        (user, topic) was never synced; honesty over a fabricated
        success, the same posture InsufficientRecallHistoryError's
        callers already expect from this integration. Returns True
        otherwise, including when the Google event was already gone on
        Google's side out of band (`CalendarEventNotFoundError` is
        swallowed there): the caller's goal, "no lingering revision event
        for this topic," is already true in that case, so there is
        nothing meaningful left to fail on."""
        existing = await self._recall_calendar_event_repository.get_by_user_and_topic(user_id, topic_id)
        if existing is None:
            return False

        try:
            await self._calendar_service.delete_event(user_id, existing.calendar_event_id)
        except CalendarEventNotFoundError:
            pass

        await self._recall_calendar_event_repository.delete_by_user_and_topic(user_id, topic_id)
        return True

    async def delete_events_for_user(self, user_id: uuid.UUID) -> int:
        """Delete every revision calendar event this user has ever synced,
        across all topics, and clear this integration's own bookkeeping for
        them - the bulk sibling of delete_event, same shape as
        PlannerCalendarSyncService.delete_events(plan_id). Returns how many
        events were deleted. A per-row CalendarEventNotFoundError is
        swallowed for the same reason as delete_event: the caller's goal is
        already true in that case."""
        mappings = await self._recall_calendar_event_repository.list_by_user_id(user_id)
        for mapping in mappings:
            try:
                await self._calendar_service.delete_event(mapping.user_id, mapping.calendar_event_id)
            except CalendarEventNotFoundError:
                pass

        await self._recall_calendar_event_repository.delete_by_user_id(user_id)
        return len(mappings)
