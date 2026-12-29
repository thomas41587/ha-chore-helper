"""Tests for issue #84: a time of day at which a chore is due."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta

import pytest
from homeassistant.components.calendar import CalendarEvent
from homeassistant.core import HomeAssistant, State
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import async_fire_time_changed, mock_restore_cache

from custom_components.chore_helper import const
from custom_components.chore_helper.due_time import event_period

ENTITY_ID = "sensor.test_chore"


@pytest.fixture(autouse=True)
async def berlin(hass: HomeAssistant) -> None:
    """Use a time zone with daylight saving changes."""
    await hass.config.async_set_time_zone("Europe/Berlin")


@pytest.fixture
def expected_lingering_timers() -> bool:
    """Allow timers at the end of a test.

    The chore and Home Assistant's calendar entity both wait for a point in time.
    test_timer_removed checks that the chore cleans up its own timer.
    """
    return True


def local(text: str) -> datetime:
    """Return a local datetime."""
    return datetime.fromisoformat(text).replace(tzinfo=dt_util.get_default_time_zone())


async def move_to(hass: HomeAssistant, freezer, when: datetime) -> None:
    """Move the clock and fire the timers that are due."""
    freezer.move_to(when)
    async_fire_time_changed(hass, when)
    await hass.async_block_till_done()


async def complete(hass: HomeAssistant) -> State:
    """Complete the chore and return its new state."""
    await hass.services.async_call(
        const.DOMAIN, "complete", {"entity_id": ENTITY_ID}, blocking=True
    )
    entity = hass.data[const.DOMAIN][const.SENSOR_PLATFORM][ENTITY_ID]
    entity.async_write_ha_state()
    return hass.states.get(ENTITY_ID)


async def test_overdue_at_due_time(hass: HomeAssistant, setup_chore, freezer) -> None:
    """The chore becomes overdue at the due time, without waiting for an update."""
    freezer.move_to(local("2026-01-05 08:00"))
    await setup_chore(due_time="20:00:00")
    state = hass.states.get(ENTITY_ID)
    assert state.state == "0"
    assert state.attributes["due_time"] == "20:00:00"
    assert state.attributes["next_due"] == local("2026-01-05 20:00")
    assert state.attributes["overdue"] is False
    assert state.attributes["icon"] == const.DEFAULT_ICON_TODAY

    await move_to(hass, freezer, local("2026-01-05 19:59"))
    assert hass.states.get(ENTITY_ID).attributes["overdue"] is False

    # Only the timer of the chore may do this, so do not let the poll run.
    entity = hass.data[const.DOMAIN][const.SENSOR_PLATFORM][ENTITY_ID]
    entity.platform.async_unsub_polling()
    await move_to(hass, freezer, local("2026-01-05 20:00"))
    state = hass.states.get(ENTITY_ID)
    assert state.state == "0"
    assert state.attributes["overdue"] is True
    assert state.attributes["overdue_days"] == 0
    assert state.attributes["icon"] == const.DEFAULT_ICON_OVERDUE


async def test_overdue_next_day(hass: HomeAssistant, setup_chore, freezer) -> None:
    """The days overdue are counted from the day after the due day."""
    freezer.move_to(local("2026-01-05 21:00"))
    await setup_chore(due_time="20:00:00")
    assert hass.states.get(ENTITY_ID).attributes["overdue"] is True

    await move_to(hass, freezer, local("2026-01-06 08:00"))
    state = hass.states.get(ENTITY_ID)
    assert state.state == "-1"
    assert state.attributes["overdue"] is True
    assert state.attributes["overdue_days"] == 1


async def test_without_due_time(hass: HomeAssistant, setup_chore, freezer) -> None:
    """Without a due time the chore is not overdue on the due day."""
    freezer.move_to(local("2026-01-05 08:00"))
    await setup_chore()
    await move_to(hass, freezer, local("2026-01-05 23:58"))
    state = hass.states.get(ENTITY_ID)
    assert state.state == "0"
    assert state.attributes["due_time"] is None
    assert state.attributes["next_due"] is None
    assert state.attributes["overdue"] is False
    assert state.attributes["icon"] == const.DEFAULT_ICON_TODAY


@pytest.mark.parametrize("frequency", ["every-n-days", "after-n-days"])
async def test_complete_late_keeps_due_time(
    hass: HomeAssistant, setup_chore, freezer, frequency
) -> None:
    """Completing the chore late does not move the next due time."""
    freezer.move_to(local("2026-01-05 21:00"))
    await setup_chore(due_time="20:00:00", frequency=frequency, period=1)
    state = await complete(hass)
    assert state.state == "1"
    assert state.attributes["overdue"] is False
    assert state.attributes["next_due"] == local("2026-01-06 20:00")

    await move_to(hass, freezer, local("2026-01-06 20:00"))
    assert hass.states.get(ENTITY_ID).attributes["overdue"] is True


async def test_complete_early(hass: HomeAssistant, setup_chore, freezer) -> None:
    """A chore completed before its due time does not become overdue that day."""
    freezer.move_to(local("2026-01-05 18:00"))
    await setup_chore(due_time="20:00:00")
    await complete(hass)
    await move_to(hass, freezer, local("2026-01-05 20:00"))
    state = hass.states.get(ENTITY_ID)
    assert state.state == "7"
    assert state.attributes["overdue"] is False


@pytest.mark.parametrize(
    ("day", "due_time", "expected_utc"),
    [
        ("2026-03-28", "20:00:00", "2026-03-28T19:00:00+00:00"),
        ("2026-03-29", "20:00:00", "2026-03-29T18:00:00+00:00"),
        # 02:30 does not exist on this day, 03:30 summer time is used.
        ("2026-03-29", "02:30:00", "2026-03-29T01:30:00+00:00"),
        # 02:30 exists twice on this day, the first one counts.
        ("2026-10-25", "02:30:00", "2026-10-25T00:30:00+00:00"),
        ("2026-10-25", "20:00:00", "2026-10-25T19:00:00+00:00"),
    ],
)
async def test_daylight_saving(
    hass: HomeAssistant, setup_chore, freezer, day, due_time, expected_utc
) -> None:
    """The due time is a local time, also when the clocks change."""
    expected = datetime.fromisoformat(expected_utc)
    freezer.move_to(local(f"{day} 00:10"))
    await setup_chore(due_time=due_time, start_date=day)
    next_due = hass.states.get(ENTITY_ID).attributes["next_due"]
    assert dt_util.as_utc(next_due) == expected
    assert next_due == dt_util.as_local(expected)

    await move_to(hass, freezer, expected - timedelta(minutes=1))
    assert hass.states.get(ENTITY_ID).attributes["overdue"] is False
    await move_to(hass, freezer, expected)
    assert hass.states.get(ENTITY_ID).attributes["overdue"] is True
    # In the repeated hour the clock shows an earlier time again.
    await move_to(hass, freezer, expected + timedelta(minutes=45))
    entity = hass.data[const.DOMAIN][const.SENSOR_PLATFORM][ENTITY_ID]
    entity.update_state()
    assert entity.overdue is True


async def test_timer_removed(hass: HomeAssistant, setup_chore, freezer) -> None:
    """Removing the chore removes its timer."""
    freezer.move_to(local("2026-01-05 08:00"))
    entry = await setup_chore(due_time="20:00:00")
    entity = hass.data[const.DOMAIN][const.SENSOR_PLATFORM][ENTITY_ID]
    assert entity._unsub_due_time is not None
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert entity._unsub_due_time is None
    entity.update_state()
    assert entity._unsub_due_time is None


async def test_manual_chore_after_restart(
    hass: HomeAssistant, setup_chore, freezer
) -> None:
    """A manual chore is restored with its timer; its date is not recalculated."""
    freezer.move_to(local("2026-01-08 08:00"))
    mock_restore_cache(
        hass,
        [State(ENTITY_ID, "0", {"next_due_date": "2026-01-08", "overdue": False})],
    )
    await setup_chore(due_time="20:00:00", manual_update=True)
    assert hass.states.get(ENTITY_ID).attributes["overdue"] is False

    await move_to(hass, freezer, local("2026-01-08 20:00"))
    state = hass.states.get(ENTITY_ID)
    assert state.attributes["overdue"] is True
    assert state.attributes["next_due_date"] == date(2026, 1, 8)


async def test_calendar(hass: HomeAssistant, setup_chore, freezer) -> None:
    """A chore with a due time is a timed event, another chore an all-day one."""
    freezer.move_to(local("2026-01-05 08:00"))
    await setup_chore(due_time="20:00:00")
    await setup_chore("All day")

    async def events(start: str, end: str) -> list[dict]:
        result = await hass.services.async_call(
            "calendar",
            "get_events",
            {
                "entity_id": "calendar.chores",
                "start_date_time": local(start),
                "end_date_time": local(end),
            },
            blocking=True,
            return_response=True,
        )
        return result["calendar.chores"]["events"]

    found = {
        e["summary"]: (e["start"], e["end"])
        for e in await events("2026-01-05 00:00", "2026-01-06 00:00")
    }
    assert found == {
        "Test chore": ("2026-01-05T20:00:00+01:00", "2026-01-05T20:30:00+01:00"),
        "All day": ("2026-01-05", "2026-01-06"),
    }
    # A timed event outside the requested hours is not returned.
    found = await events("2026-01-05 08:00", "2026-01-05 12:00")
    assert [e["summary"] for e in found] == ["All day"]


async def test_calendar_next_event(hass: HomeAssistant, setup_chore, freezer) -> None:
    """The state of the calendar uses the due time."""
    freezer.move_to(local("2026-01-05 08:00"))
    await setup_chore(due_time="20:00:00")
    data = hass.data[const.DOMAIN][const.CALENDAR_PLATFORM]
    freezer.move_to(local("2026-01-05 08:05"))
    await data.async_update()
    assert data.event.start == local("2026-01-05 20:00")
    assert data.event.end == local("2026-01-05 20:30")


@pytest.mark.parametrize(
    ("day", "due_time"),
    [
        (date(2026, 3, 29), time(1, 45)),
        (date(2026, 3, 29), time(2, 30)),
        (date(2026, 10, 25), time(2, 45)),
    ],
)
async def test_calendar_event_daylight_saving(day: date, due_time: time) -> None:
    """The calendar accepts events around a daylight saving change."""
    start, end = event_period(day, due_time)
    event = CalendarEvent(summary="Test chore", start=start, end=end)
    assert dt_util.as_utc(event.end) > dt_util.as_utc(event.start)


async def test_config_and_options_flow(hass: HomeAssistant, freezer) -> None:
    """The due time can be set, changed and cleared."""
    freezer.move_to(local("2026-01-05 08:00"))
    detail = {"period": 1, "start_date": "2026-01-05"}
    result = await hass.config_entries.flow.async_init(
        const.DOMAIN, context={"source": "user"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"name": "Test chore", "frequency": "every-n-days", "due_time": "7:05"},
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], detail)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    entry = result["result"]
    await hass.async_block_till_done()
    assert entry.options["due_time"] == "07:05:00"

    for user_input, expected in (({"due_time": "20:00:00"}, "20:00:00"), ({}, None)):
        result = await hass.config_entries.options.async_init(entry.entry_id)
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {"frequency": "every-n-days", **user_input}
        )
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], detail
        )
        assert result["type"] is FlowResultType.CREATE_ENTRY
        await hass.async_block_till_done()
        assert entry.options.get("due_time") == expected
        assert hass.states.get(ENTITY_ID).attributes["due_time"] == expected


async def test_clear_due_time_when_overdue(
    hass: HomeAssistant, setup_chore, freezer
) -> None:
    """Clearing the due time of an overdue chore makes it due today again."""
    freezer.move_to(local("2026-01-05 21:00"))
    entry = await setup_chore(due_time="20:00:00")
    assert hass.states.get(ENTITY_ID).attributes["overdue"] is True
    options = {k: v for k, v in entry.options.items() if k != "due_time"}
    hass.config_entries.async_update_entry(entry, options=options)
    await hass.async_block_till_done()
    assert hass.states.get(ENTITY_ID).attributes["overdue"] is False
