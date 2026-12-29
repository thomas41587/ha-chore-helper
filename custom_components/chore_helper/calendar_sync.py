"""Write the next due date of a chore to an existing calendar.

Events are created with the public `calendar.create_event` action. That action does not
return the event, and there is no action to delete one. Reading UIDs and deleting
therefore use the public methods of the calendar entity, the same ones that the
Home Assistant calendar dashboard uses.

An event is only deleted if it is certain that this module created it: its UID must have
appeared while we created it, and its content must still be exactly what we wrote.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable
from dataclasses import asdict, dataclass, replace
from datetime import date, datetime, timedelta
from typing import TYPE_CHECKING, Any

from homeassistant.components.calendar import (
    CREATE_EVENT_SERVICE,
    CalendarEntity,
    CalendarEntityFeature,
    CalendarEvent,
)
from homeassistant.components.calendar import DOMAIN as CALENDAR_DOMAIN
from homeassistant.components.calendar.const import DATA_COMPONENT
from homeassistant.core import CALLBACK_TYPE, HassJob, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import async_get_platforms
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.start import async_at_started
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
from homeassistant.util.hass_dict import HassKey

from . import const
from .const import LOGGER

if TYPE_CHECKING:
    from .chore import Chore

STORAGE_KEY = f"{const.DOMAIN}.calendar_sync"
STORAGE_VERSION = 1

# Automations can move a date several times in a row, only the result is written.
DEBOUNCE = timedelta(seconds=5)
RETRY_INTERVAL = timedelta(minutes=5)
CALENDAR_TIMEOUT = 60  # seconds
EVENT_DURATION = timedelta(hours=1)
# Stop trying to delete an old event after this time.
CLEANUP_MAX_AGE = timedelta(days=30)


class CalendarNotReady(HomeAssistantError):
    """The calendar entity is missing or unavailable."""


@dataclass(frozen=True, slots=True)
class SyncedEvent:
    """An event as we write it to a calendar.

    Start and end are ISO dates, or ISO datetimes in UTC. The UID is only set if it is
    certain that we created the event.
    """

    chore: str
    calendar: str
    summary: str
    start: str
    end: str
    description: str
    uid: str | None = None
    outdated_since: str | None = None

    @property
    def content(self) -> tuple[str, str, str, str]:
        """Return what must match exactly."""
        return (self.summary, self.start, self.end, self.description)

    def is_same(self, other: SyncedEvent) -> bool:
        """Return whether both describe the same event in the same calendar."""
        return self.calendar == other.calendar and self.content == other.content


def _to_text(value: date | datetime) -> str:
    if isinstance(value, datetime):
        return dt_util.as_utc(value).isoformat()
    return value.isoformat()


def _from_text(value: str) -> date | datetime:
    if "T" in value:
        return dt_util.as_local(datetime.fromisoformat(value))
    return date.fromisoformat(value)


def _content(event: CalendarEvent) -> tuple[str, str, str, str]:
    """Return the content of a calendar event, comparable to SyncedEvent.content."""
    return (
        event.summary.strip(),
        _to_text(event.start),
        _to_text(event.end),
        (event.description or "").strip(),
    )


def _wanted_event(chore: Chore) -> SyncedEvent | None:
    """Return the event the calendar should contain for a chore."""
    options = chore.config_entry.options
    calendar = options.get(const.CONF_TARGET_CALENDAR)
    due_date = chore.next_due_date
    if not calendar or due_date is None:
        return None
    start: date | datetime = due_date
    end: date | datetime = due_date + timedelta(days=1)
    if (due_time := chore.due_time) is not None:
        start = dt_util.as_utc(
            datetime.combine(due_date, due_time, dt_util.get_default_time_zone())
        )
        end = start + EVENT_DURATION
    return SyncedEvent(
        chore=chore.config_entry.entry_id,
        calendar=calendar,
        summary=(chore.name or const.DEFAULT_NAME).strip(),
        start=_to_text(start),
        end=_to_text(end),
        description=(options.get(const.CONF_NOTES) or "").strip(),
    )


class CalendarSync:
    """Keep one event per chore in the calendars that the chores select."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize without any events."""
        self._hass = hass
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, STORAGE_KEY)
        # What the calendars contain, by config entry ID
        self._events: dict[str, SyncedEvent] = {}
        # Events we created that have to be deleted
        self._cleanup: list[SyncedEvent] = []
        # What the calendars should contain, by config entry ID
        self._wanted: dict[str, SyncedEvent | None] = {}
        self._warned: set[tuple[str, ...]] = set()
        self._lock = asyncio.Lock()
        self._started = False
        self._cancel_timer: CALLBACK_TYPE | None = None

    async def async_load(self) -> None:
        """Load what was created before the restart."""
        if data := await self._store.async_load():
            self._events = {
                entry_id: SyncedEvent(**event)
                for entry_id, event in data["events"].items()
            }
            self._cleanup = [SyncedEvent(**event) for event in data["cleanup"]]
        for entry_id in self._events:
            if self._hass.config_entries.async_get_entry(entry_id) is None:
                self._wanted[entry_id] = None

        @callback
        def _started(_: HomeAssistant) -> None:
            self._started = True
            if self._wanted or self._cleanup:
                self._schedule(DEBOUNCE)

        async_at_started(self._hass, _started)

    @callback
    def async_request(self, entry_id: str, event: SyncedEvent | None) -> None:
        """Set the event a chore should have, or None for no event."""
        if event is None and entry_id not in self._events | self._wanted:
            return
        self._wanted[entry_id] = event
        self._schedule(DEBOUNCE)

    @callback
    def async_forget(self, entry_id: str) -> None:
        """Stop writing for a chore that is unloaded, but keep its event."""
        if self._wanted.get(entry_id) is not None:
            del self._wanted[entry_id]

    @callback
    def _schedule(self, delay: timedelta) -> None:
        if not self._started:
            return
        if self._cancel_timer is not None:
            self._cancel_timer()
        self._cancel_timer = async_call_later(
            self._hass, delay, HassJob(self._async_run, cancel_on_shutdown=True)
        )

    async def _async_run(self, _: datetime) -> None:
        """Bring the calendars up to date, and try again later if that fails."""
        self._cancel_timer = None
        async with self._lock:
            complete = True
            for entry_id, event in list(self._wanted.items()):
                complete &= await self._async_sync_chore(entry_id, event)
            for event in list(self._cleanup):
                if await self._async_try("delete", event, self._async_delete(event)):
                    self._cleanup.remove(event)
                    await self._async_save()
                else:
                    complete = False
        if not complete and self._cancel_timer is None:
            self._schedule(RETRY_INTERVAL)

    async def _async_sync_chore(
        self, entry_id: str, wanted: SyncedEvent | None
    ) -> bool:
        """Create the event of one chore if needed, return False to try again."""
        current = self._events.get(entry_id)
        if current and wanted and current.is_same(wanted):
            return True
        if current:
            del self._events[entry_id]
            if current.uid:
                self._cleanup.append(
                    replace(current, outdated_since=dt_util.utcnow().isoformat())
                )
            await self._async_save()
        if wanted is None:
            if self._wanted.get(entry_id) is None:
                self._wanted.pop(entry_id, None)
            return True
        for old in self._cleanup:
            if old.chore == entry_id and old.is_same(wanted):
                # The date moved back before the old event was deleted
                self._cleanup.remove(old)
                self._events[entry_id] = replace(old, outdated_since=None)
                await self._async_save()
                return True
        return await self._async_try("create", wanted, self._async_create(wanted))

    async def _async_try(
        self, action: str, event: SyncedEvent, job: Awaitable[None]
    ) -> bool:
        """Run a job, and log only the first of several failures in a row."""
        not_ready = (event.calendar,)
        failed = (event.calendar, event.chore, action)
        try:
            async with asyncio.timeout(CALENDAR_TIMEOUT):
                await job
        except Exception as err:  # calendars of any integration can raise anything
            if isinstance(err, CalendarNotReady):
                key = not_ready
            else:
                key = failed
                self._warned.discard(not_ready)
            if key not in self._warned:
                self._warned.add(key)
                LOGGER.warning(
                    "Cannot update %s for chore %s, trying again every %d minutes: %s",
                    event.calendar,
                    event.summary,
                    RETRY_INTERVAL.total_seconds() // 60,
                    err or type(err).__name__,
                )
            return False
        self._warned -= {not_ready, failed}
        return True

    async def _async_create(self, wanted: SyncedEvent) -> None:
        """Create an event unless the calendar already contains it."""
        entity = self._get_calendar(wanted.calendar)
        if not (entity.supported_features or 0) & CalendarEntityFeature.CREATE_EVENT:
            raise HomeAssistantError("the calendar does not support creating events")

        before = await self._async_get_events(entity, wanted)
        # An identical event can be ours, from an attempt that reported an error or
        # from before a date moved back and forth. We cannot prove that, so use it
        # without its UID. Events that belong to other chores do not count.
        taken = sum(
            event.is_same(wanted) for event in [*self._events.values(), *self._cleanup]
        )
        uid = None
        if sum(_content(event) == wanted.content for event in before) <= taken:
            await self._async_call_create(wanted)
            uid = await self._async_find_new_uid(entity, wanted, before)
        self._events[wanted.chore] = replace(wanted, uid=uid)
        await self._async_save()

    async def _async_call_create(self, wanted: SyncedEvent) -> None:
        suffix = "_time" if "T" in wanted.start else ""
        data = {
            "entity_id": wanted.calendar,
            "summary": wanted.summary,
            f"start_date{suffix}": _from_text(wanted.start),
            f"end_date{suffix}": _from_text(wanted.end),
        }
        if wanted.description:
            data["description"] = wanted.description
        await self._hass.services.async_call(
            CALENDAR_DOMAIN, CREATE_EVENT_SERVICE, data, blocking=True
        )

    async def _async_find_new_uid(
        self, entity: CalendarEntity, wanted: SyncedEvent, before: list[CalendarEvent]
    ) -> str | None:
        """Return the UID of the event we just created, if there is no doubt."""
        try:
            after = await self._async_get_events(entity, wanted)
        except Exception as err:  # the event exists, so this must not cause a retry
            LOGGER.debug("Cannot read back the event from %s: %s", wanted.calendar, err)
            return None
        known = {event.uid for event in before if event.uid}
        new = [
            event
            for event in after
            if _content(event) == wanted.content and event.uid not in known
        ]
        return new[0].uid if len(new) == 1 else None

    async def _async_delete(self, old: SyncedEvent) -> None:
        """Delete an event we created, if it is still exactly that event."""
        if (
            old.outdated_since
            and dt_util.utcnow() - datetime.fromisoformat(old.outdated_since)
            > CLEANUP_MAX_AGE
        ):
            return
        entity = self._get_calendar(old.calendar)
        if not (entity.supported_features or 0) & CalendarEntityFeature.DELETE_EVENT:
            return
        found = [
            event
            for event in await self._async_get_events(entity, old)
            if event.uid == old.uid
        ]
        if (
            not old.uid
            or len(found) != 1
            or _content(found[0]) != old.content
            or found[0].rrule
            or found[0].recurrence_id
        ):
            LOGGER.debug("Not deleting a changed or missing event: %s", old)
            return
        await entity.async_delete_event(old.uid)

    def _get_calendar(self, entity_id: str) -> CalendarEntity:
        component = self._hass.data.get(DATA_COMPONENT)
        entity = component.get_entity(entity_id) if component else None
        if entity is None:
            raise CalendarNotReady("the calendar does not exist")
        if not entity.available:
            raise CalendarNotReady("the calendar is unavailable")
        return entity

    async def _async_get_events(
        self, entity: CalendarEntity, event: SyncedEvent
    ) -> list[CalendarEvent]:
        """Return all events in the time range of an event."""
        start, end = (
            value if isinstance(value, datetime) else dt_util.start_of_local_day(value)
            for value in (_from_text(event.start), _from_text(event.end))
        )
        return await entity.async_get_events(self._hass, start, end)

    async def _async_save(self) -> None:
        await self._store.async_save(
            {
                "events": {key: asdict(event) for key, event in self._events.items()},
                "cleanup": [asdict(event) for event in self._cleanup],
            }
        )


DATA_CALENDAR_SYNC: HassKey[CalendarSync] = HassKey(STORAGE_KEY)


async def async_setup(hass: HomeAssistant) -> None:
    """Load the stored events."""
    sync = CalendarSync(hass)
    await sync.async_load()
    hass.data[DATA_CALENDAR_SYNC] = sync


@callback
def async_request_sync(chore: Chore) -> None:
    """Write the next due date of a chore to its calendar soon."""
    entities = chore.hass.data[const.DOMAIN][const.SENSOR_PLATFORM]
    if entities.get(chore.entity_id) is not chore:
        # The first update runs before the last completion is restored
        return
    if sync := chore.hass.data.get(DATA_CALENDAR_SYNC):
        sync.async_request(chore.config_entry.entry_id, _wanted_event(chore))


@callback
def async_unload_chore(hass: HomeAssistant, entry_id: str) -> None:
    """Stop writing for a chore, its event stays."""
    if sync := hass.data.get(DATA_CALENDAR_SYNC):
        sync.async_forget(entry_id)


@callback
def async_remove_chore(hass: HomeAssistant, entry_id: str) -> None:
    """Delete the event of a chore that was removed."""
    if sync := hass.data.get(DATA_CALENDAR_SYNC):
        sync.async_request(entry_id, None)


@callback
def async_own_calendars(hass: HomeAssistant) -> list[str]:
    """Return the calendar entities of this integration."""
    return sorted(
        entity_id
        for platform in async_get_platforms(hass, const.DOMAIN)
        if platform.domain == CALENDAR_DOMAIN
        for entity_id in platform.entities
    )
