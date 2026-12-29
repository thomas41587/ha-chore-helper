"""Tests for writing the next due date to an existing calendar (#57).

The core `local_calendar` integration needs the `ical` package, which is not part of
the test environment, so these tests use a calendar entity that keeps its events in
memory and offers the same create and delete methods.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

import pytest
from homeassistant.components.calendar import (
    CalendarEntity,
    CalendarEntityFeature,
    CalendarEvent,
)
from homeassistant.components.calendar.const import DATA_COMPONENT
from homeassistant.core import CoreState, HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import async_fire_time_changed

from custom_components.chore_helper import calendar_sync, const

FAMILY = "calendar.family"
SENSOR = "sensor.test_chore"
CREATE = CalendarEntityFeature.CREATE_EVENT
CREATE_DELETE = CREATE | CalendarEntityFeature.DELETE_EVENT

pytestmark = pytest.mark.freeze_time("2026-01-06 12:00:00")


class MemoryCalendar(CalendarEntity):
    """A calendar that keeps its events in memory."""

    _attr_should_poll = False

    def __init__(self, features: CalendarEntityFeature, name: str = "Family") -> None:
        """Create an empty calendar."""
        self._attr_name = name
        self._attr_supported_features = features
        self._attr_available = True
        self.events: list[CalendarEvent] = []
        self.create_calls = 0
        self.deleted: list[str] = []
        self.fail_create: Exception | None = None
        self.fail_delete: Exception | None = None
        self.fail_after_create: Exception | None = None

    @property
    def event(self) -> CalendarEvent | None:
        """Return no current event."""
        return None

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        """Return the events that overlap the range."""
        return [
            event
            for event in self.events
            if event.start_datetime_local < end_date
            and event.end_datetime_local > start_date
        ]

    async def async_create_event(self, **kwargs: Any) -> None:
        """Store an event."""
        self.create_calls += 1
        if self.fail_create:
            raise self.fail_create
        self.add(
            kwargs["summary"],
            kwargs["dtstart"],
            kwargs["dtend"],
            kwargs.get("description"),
        )
        if self.fail_after_create:
            raise self.fail_after_create

    async def async_delete_event(
        self,
        uid: str,
        recurrence_id: str | None = None,
        recurrence_range: str | None = None,
    ) -> None:
        """Delete an event."""
        if self.fail_delete:
            raise self.fail_delete
        self.deleted.append(uid)
        self.events = [event for event in self.events if event.uid != uid]

    def add(
        self, summary: str, start: Any, end: Any, description: str | None = None
    ) -> CalendarEvent:
        """Add an event with a fresh UID."""
        self._count = getattr(self, "_count", 0) + 1
        event = CalendarEvent(
            summary=summary,
            start=start,
            end=end,
            description=description,
            uid=f"uid-{self._count}",
        )
        self.events.append(event)
        return event


@pytest.fixture
def expected_lingering_timers() -> bool:
    """Allow the alarms that core sets for events in the built-in chore calendar."""
    return True


@pytest.fixture
def add_calendar(hass: HomeAssistant):
    """Return a function that adds a calendar entity."""

    async def _add(
        features: CalendarEntityFeature = CREATE_DELETE, name: str = "Family"
    ) -> MemoryCalendar:
        assert await async_setup_component(hass, "calendar", {})
        calendar = MemoryCalendar(features, name)
        await hass.data[DATA_COMPONENT].async_add_entities([calendar])
        await hass.async_block_till_done()
        return calendar

    return _add


async def _wait(hass: HomeAssistant, freezer, seconds: float = 6) -> None:
    """Let time pass and finish the work that becomes due."""
    freezer.tick(timedelta(seconds=seconds))
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done()


async def _reloaded(hass: HomeAssistant, freezer) -> None:
    """Wait until a reloaded chore was polled and synced."""
    await hass.async_block_till_done()
    await _wait(hass, freezer, 11)
    await _wait(hass, freezer)


async def _complete(hass: HomeAssistant) -> None:
    await hass.services.async_call(
        const.DOMAIN, "complete", {"entity_id": SENSOR}, blocking=True
    )


def _due(hass: HomeAssistant) -> date:
    return hass.states.get(SENSOR).attributes["next_due_date"]


async def test_creates_one_all_day_event(
    hass: HomeAssistant, setup_chore, add_calendar, freezer
) -> None:
    """Only the next due date is written, once, with the notes."""
    calendar = await add_calendar()
    await setup_chore(target_calendar=FAMILY, notes="Use the blue cloth")
    await _wait(hass, freezer)

    assert len(calendar.events) == 1
    event = calendar.events[0]
    assert event.summary == "Test chore"
    assert event.description == "Use the blue cloth"
    assert event.start == _due(hass)
    assert event.end == event.start + timedelta(days=1)

    await hass.services.async_call(
        const.DOMAIN, "update_state", {"entity_id": SENSOR}, blocking=True
    )
    await _wait(hass, freezer)
    assert calendar.create_calls == 1


async def test_creates_timed_event(
    hass: HomeAssistant, setup_chore, add_calendar, freezer
) -> None:
    """A due time makes the event a timed one."""
    calendar = await add_calendar()
    await setup_chore(target_calendar=FAMILY, due_time="18:30:00")
    await _wait(hass, freezer)

    (event,) = calendar.events
    start = dt_util.as_local(event.start)
    assert (start.date(), start.hour, start.minute) == (_due(hass), 18, 30)
    assert event.end - event.start == timedelta(minutes=30)


async def test_without_option_nothing_is_written(
    hass: HomeAssistant, setup_chore, add_calendar, freezer
) -> None:
    """Existing chores do not touch any calendar."""
    calendar = await add_calendar()
    await setup_chore()
    await _wait(hass, freezer)
    await _complete(hass)
    await _wait(hass, freezer)
    assert calendar.create_calls == 0


async def test_date_change_replaces_own_event(
    hass: HomeAssistant, setup_chore, add_calendar, freezer
) -> None:
    """The old event goes away, events of other people stay."""
    calendar = await add_calendar()
    await setup_chore(target_calendar=FAMILY)
    await _wait(hass, freezer)
    (old,) = calendar.events
    foreign = calendar.add(old.summary, old.start, old.end)

    await _complete(hass)
    await _wait(hass, freezer)

    assert calendar.deleted == [old.uid]
    assert foreign in calendar.events
    assert len(calendar.events) == 2
    assert calendar.events[1].start > old.start


async def test_several_quick_changes_write_once(
    hass: HomeAssistant, setup_chore, add_calendar, freezer
) -> None:
    """Dates that only exist for a moment do not reach the calendar."""
    calendar = await add_calendar(CREATE)
    await setup_chore(target_calendar=FAMILY)
    await _complete(hass)
    await hass.services.async_call(
        const.DOMAIN,
        "add_date",
        {"entity_id": SENSOR, "date": "2026-01-08"},
        blocking=True,
    )
    await _wait(hass, freezer)
    assert calendar.create_calls == 1


async def test_edited_event_is_left_alone(
    hass: HomeAssistant, setup_chore, add_calendar, freezer
) -> None:
    """An event that somebody changed is no longer ours to delete."""
    calendar = await add_calendar()
    await setup_chore(target_calendar=FAMILY)
    await _wait(hass, freezer)
    calendar.events[0].description = "Dad does this one"

    await _complete(hass)
    await _wait(hass, freezer)
    assert calendar.deleted == []
    assert len(calendar.events) == 2


async def test_calendar_without_delete_keeps_old_event(
    hass: HomeAssistant, setup_chore, add_calendar, freezer
) -> None:
    """A calendar that can only create events keeps the old one."""
    calendar = await add_calendar(CREATE)
    await setup_chore(target_calendar=FAMILY)
    await _wait(hass, freezer)
    await _complete(hass)
    await _wait(hass, freezer)
    assert calendar.deleted == []
    assert len(calendar.events) == 2


async def test_identical_existing_event_is_not_duplicated_or_deleted(
    hass: HomeAssistant, setup_chore, add_calendar, freezer
) -> None:
    """An identical event that was already there is used, but never deleted."""
    calendar = await add_calendar()
    calendar.add("Test chore", date(2026, 1, 5), date(2026, 1, 6))
    await setup_chore(target_calendar=FAMILY)
    await _wait(hass, freezer)
    assert _due(hass) == date(2026, 1, 5)
    assert calendar.create_calls == 0

    await _complete(hass)
    await _wait(hass, freezer)
    assert calendar.deleted == []
    assert len(calendar.events) == 2


async def test_same_named_chores_have_their_own_events(
    hass: HomeAssistant, setup_chore, add_calendar, freezer
) -> None:
    """Completing one of two identical chores keeps the event of the other."""
    calendar = await add_calendar()
    await setup_chore(target_calendar=FAMILY)
    await setup_chore(target_calendar=FAMILY)
    await _wait(hass, freezer)
    assert len(calendar.events) == 2

    await _complete(hass)
    await _wait(hass, freezer)
    assert len(calendar.deleted) == 1
    assert [e.start for e in calendar.events].count(date(2026, 1, 5)) == 1


async def test_restart_creates_no_duplicate(
    hass: HomeAssistant, setup_chore, add_calendar, freezer, hass_storage
) -> None:
    """What was created is stored, and a fresh start reads it back."""
    calendar = await add_calendar()
    entry = await setup_chore(target_calendar=FAMILY)
    await _wait(hass, freezer)
    (event,) = calendar.events
    stored = hass_storage[calendar_sync.STORAGE_KEY]["data"]
    assert stored["events"][entry.entry_id]["uid"] == event.uid

    # A fresh manager, as after a restart. The user removed the event meanwhile,
    # which must not bring it back either.
    calendar.events.clear()
    await calendar_sync.async_setup(hass)
    await hass.services.async_call(
        const.DOMAIN, "update_state", {"entity_id": SENSOR}, blocking=True
    )
    await _wait(hass, freezer)
    assert calendar.create_calls == 1


async def test_reload_creates_no_duplicate(
    hass: HomeAssistant, setup_chore, add_calendar, freezer
) -> None:
    """An unrelated option change recreates the entity, not the event."""
    calendar = await add_calendar()
    entry = await setup_chore(target_calendar=FAMILY)
    await _complete(hass)
    await _wait(hass, freezer, 11)
    await _wait(hass, freezer)
    assert calendar.create_calls == 1

    hass.config_entries.async_update_entry(
        entry, options={**entry.options, const.CONF_FORECAST_DATES: 5}
    )
    await _reloaded(hass, freezer)
    assert calendar.create_calls == 1
    assert calendar.deleted == []


async def test_waits_for_start(
    hass: HomeAssistant, setup_chore, add_calendar, freezer, caplog
) -> None:
    """Nothing is attempted while Home Assistant is still starting."""
    hass.set_state(CoreState.starting)
    await setup_chore(target_calendar=FAMILY)
    await _wait(hass, freezer, 11)
    assert "Cannot update" not in caplog.text

    calendar = await add_calendar()
    await hass.async_start()
    await _reloaded(hass, freezer)
    assert calendar.create_calls == 1


async def test_unavailable_calendar_is_retried_with_one_warning(
    hass: HomeAssistant, setup_chore, add_calendar, freezer, caplog
) -> None:
    """A missing or unavailable calendar causes one warning and later works."""
    await setup_chore(target_calendar=FAMILY)
    await setup_chore("Other chore", target_calendar=FAMILY)
    await _wait(hass, freezer)
    for _ in range(3):
        await _wait(hass, freezer, 301)
    assert caplog.text.count("Cannot update calendar.family") == 1

    calendar = await add_calendar()
    await _wait(hass, freezer, 301)
    assert len(calendar.events) == 2


async def test_failed_create_is_retried_with_one_warning(
    hass: HomeAssistant, setup_chore, add_calendar, freezer, caplog
) -> None:
    """Errors from the calendar are treated the same way."""
    calendar = await add_calendar()
    calendar.fail_create = HomeAssistantError("quota")
    await setup_chore(target_calendar=FAMILY)
    await _wait(hass, freezer)
    await _wait(hass, freezer, 301)
    assert calendar.create_calls == 2
    assert caplog.text.count("Cannot update calendar.family") == 1

    calendar.fail_create = None
    await _wait(hass, freezer, 301)
    assert len(calendar.events) == 1


async def test_error_after_create_makes_no_duplicate(
    hass: HomeAssistant, setup_chore, add_calendar, freezer
) -> None:
    """If the calendar stored the event but reported an error, it is not repeated."""
    calendar = await add_calendar()
    calendar.fail_after_create = HomeAssistantError("timeout")
    await setup_chore(target_calendar=FAMILY)
    await _wait(hass, freezer)
    await _wait(hass, freezer, 301)
    await _wait(hass, freezer, 301)
    assert calendar.create_calls == 1


async def test_read_only_calendar(
    hass: HomeAssistant, setup_chore, add_calendar, freezer, caplog
) -> None:
    """A calendar that cannot create events is reported once."""
    calendar = await add_calendar(CalendarEntityFeature(0))
    await setup_chore(target_calendar=FAMILY)
    await _wait(hass, freezer)
    await _wait(hass, freezer, 301)
    assert calendar.create_calls == 0
    assert caplog.text.count("does not support creating events") == 1


async def test_failed_delete_is_retried(
    hass: HomeAssistant, setup_chore, add_calendar, freezer, caplog
) -> None:
    """The new event is created even if the old one cannot be deleted yet."""
    calendar = await add_calendar()
    await setup_chore(target_calendar=FAMILY)
    await _wait(hass, freezer)
    old = calendar.events[0].uid
    calendar.fail_delete = HomeAssistantError("offline")
    await _complete(hass)
    await _wait(hass, freezer)
    await _wait(hass, freezer, 301)
    assert len(calendar.events) == 2
    assert caplog.text.count("Cannot update calendar.family") == 1

    calendar.fail_delete = None
    await _wait(hass, freezer, 301)
    assert calendar.deleted == [old]


async def test_remove_chore_deletes_event(
    hass: HomeAssistant, setup_chore, add_calendar, freezer, hass_storage
) -> None:
    """Removing the chore removes its event and its record."""
    calendar = await add_calendar()
    entry = await setup_chore(target_calendar=FAMILY)
    await _wait(hass, freezer)
    foreign = calendar.add("Test chore", date(2026, 1, 5), date(2026, 1, 6))

    await hass.config_entries.async_remove(entry.entry_id)
    await _wait(hass, freezer)
    assert calendar.events == [foreign]
    stored = hass_storage[calendar_sync.STORAGE_KEY]["data"]
    assert stored == {"events": {}, "cleanup": []}


@pytest.mark.parametrize("target", [None, "calendar.work"])
async def test_change_or_clear_target(
    hass: HomeAssistant, setup_chore, add_calendar, freezer, target
) -> None:
    """The event moves to the new calendar, or goes away with the option."""
    family = await add_calendar()
    work = await add_calendar(name="Work")
    entry = await setup_chore(target_calendar=FAMILY)
    await _wait(hass, freezer)

    options = {k: v for k, v in entry.options.items() if k != "target_calendar"}
    if target:
        options["target_calendar"] = target
    hass.config_entries.async_update_entry(entry, options=options)
    await _reloaded(hass, freezer)
    assert family.events == []
    assert len(work.events) == (1 if target else 0)


async def test_options_flow(hass: HomeAssistant, setup_chore, add_calendar) -> None:
    """The option can be set and cleared, and the own calendar is not offered."""
    await add_calendar()
    entry = await setup_chore()

    async def _save(**changes: Any):
        flow = await hass.config_entries.options.async_init(entry.entry_id)
        schema = flow["data_schema"].schema
        selector = schema[const.CONF_TARGET_CALENDAR]
        assert selector.config["exclude_entities"] == ["calendar.chores"]
        result = await hass.config_entries.options.async_configure(
            flow["flow_id"], {const.CONF_FREQUENCY: "every-n-days", **changes}
        )
        result = await hass.config_entries.options.async_configure(
            result["flow_id"],
            {const.CONF_PERIOD: 7, const.CONF_START_DATE: "2026-01-05"},
        )
        assert result["type"] is FlowResultType.CREATE_ENTRY
        await hass.async_block_till_done()

    await _save(target_calendar=FAMILY)
    assert entry.options[const.CONF_TARGET_CALENDAR] == FAMILY
    await _save()
    assert const.CONF_TARGET_CALENDAR not in entry.options
