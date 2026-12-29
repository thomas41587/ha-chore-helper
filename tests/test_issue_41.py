"""Manually added dates on chores with the "Manual" (blank) frequency."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import CoreState, HomeAssistant, State
from homeassistant.helpers.entity_component import async_update_entity
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from homeassistant.util.yaml import parse_yaml
from pytest_homeassistant.common import (
    async_capture_events,
    async_fire_time_changed,
    mock_restore_cache,
)

ENTITY = "sensor.test_chore"
NOW = "2026-01-06 12:00:00"

pytestmark = pytest.mark.freeze_time(NOW)


@pytest.fixture
def expected_lingering_timers() -> bool:
    """Allow the timer that the calendar sets for the start of the next event."""
    return True


@pytest.fixture(autouse=True)
async def utc(hass: HomeAssistant) -> None:
    """Use one time zone, so that the frozen date is the local date."""
    await hass.config.async_set_time_zone("UTC")


async def setup_blank(setup_chore, **options: Any):
    """Set up a chore as the UI creates it: without start date and period."""
    return await setup_chore(
        frequency="blank", **{"period": None, "start_date": None, **options}
    )


async def call(hass: HomeAssistant, service: str, **data: Any) -> State:
    """Call an action and return the state after the next poll."""
    await hass.services.async_call(
        "chore_helper", service, {"entity_id": ENTITY, **data}, blocking=True
    )
    return await poll(hass)


async def poll(hass: HomeAssistant) -> State:
    """Do what the regular polling does."""
    await async_update_entity(hass, ENTITY)
    await hass.async_block_till_done()
    return hass.states.get(ENTITY)


async def calendar_dates(hass: HomeAssistant) -> list[str]:
    """Return the start dates of all events on the calendar."""
    result = await hass.services.async_call(
        "calendar",
        "get_events",
        {
            "entity_id": "calendar.chores",
            "start_date_time": "2026-01-01 00:00:00",
            "end_date_time": "2026-03-01 00:00:00",
        },
        blocking=True,
        return_response=True,
    )
    return [event["start"] for event in result["calendar.chores"]["events"]]


async def test_no_dates(hass: HomeAssistant, setup_chore) -> None:
    """Without dates the chore is never due, as before."""
    await setup_blank(setup_chore)
    state = await poll(hass)
    assert state.state == "unknown"
    assert state.attributes["next_due_date"] is None
    assert await calendar_dates(hass) == []


@pytest.mark.parametrize(
    ("day", "days", "overdue"),
    [
        ("2026-01-06", "0", False),
        ("2026-01-07", "1", False),
        ("2026-01-16", "10", False),
        ("2026-01-03", "-3", True),
    ],
)
async def test_add_date(
    hass: HomeAssistant, setup_chore, day: str, days: str, overdue: bool
) -> None:
    """An added date sets the state, the attributes and the calendar."""
    await setup_blank(setup_chore)
    state = await call(hass, "add_date", date=day)
    assert state.state == days
    assert state.attributes["next_due_date"] == date.fromisoformat(day)
    assert state.attributes["overdue"] is overdue
    assert state.attributes["overdue_days"] == max(0, -int(days))
    assert state.attributes["add_dates"] == day
    assert await calendar_dates(hass) == [day]


async def test_becomes_overdue(
    hass: HomeAssistant, setup_chore, freezer: FrozenDateTimeFactory
) -> None:
    """The countdown continues on the following days."""
    await setup_blank(setup_chore)
    await call(hass, "add_date", date="2026-01-07")
    freezer.move_to("2026-01-07 00:01:00")
    assert (await poll(hass)).state == "0"
    freezer.move_to("2026-01-09 00:01:00")
    state = await poll(hass)
    assert state.state == "-2"
    assert state.attributes["overdue"] is True


async def test_complete_several_dates(
    hass: HomeAssistant, setup_chore, freezer: FrozenDateTimeFactory
) -> None:
    """Completing finishes the dates up to today and keeps the later ones."""
    await setup_blank(setup_chore)
    for day in ("2026-01-20", "2026-01-06", "2026-01-04", "2026-01-10"):
        state = await call(hass, "add_date", date=day)
    assert state.state == "-2"
    assert len(await calendar_dates(hass)) == 4

    state = await call(hass, "complete")
    assert state.state == "4"
    assert state.attributes["add_dates"] == "2026-01-10 2026-01-20"
    assert await calendar_dates(hass) == ["2026-01-10", "2026-01-20"]

    freezer.move_to("2026-01-07 08:00:00")
    assert (await poll(hass)).state == "3"


async def test_completed_date_does_not_come_back(
    hass: HomeAssistant, setup_chore, freezer: FrozenDateTimeFactory
) -> None:
    """The last date is gone after completing, also on the next days."""
    await setup_blank(setup_chore)
    await call(hass, "add_date", date="2026-01-06")
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=2))
    freezer.tick(timedelta(minutes=2))
    await async_update_entity(hass, "calendar.chores")
    assert hass.states.get("calendar.chores").attributes["message"] == "Test chore"

    state = await call(hass, "complete")
    assert state.state == "unknown"
    assert await calendar_dates(hass) == []
    freezer.tick(timedelta(minutes=2))
    await async_update_entity(hass, "calendar.chores")
    assert "message" not in hass.states.get("calendar.chores").attributes

    for day in ("2026-01-07", "2026-01-08"):
        freezer.move_to(f"{day} 08:00:00")
        state = await poll(hass)
        assert state.state == "unknown"
        assert state.attributes["overdue"] is False
    assert (await call(hass, "update_state")).state == "unknown"


async def test_complete_in_the_past(hass: HomeAssistant, setup_chore) -> None:
    """Only the dates up to the given completion date are finished."""
    await setup_blank(setup_chore)
    await call(hass, "add_date", date="2026-01-03")
    await call(hass, "add_date", date="2026-01-05")
    state = await call(hass, "complete", last_completed="2026-01-04 10:00:00")
    assert state.state == "-1"
    assert state.attributes["add_dates"] == "2026-01-05"


async def test_due_again_on_the_day_of_completion(
    hass: HomeAssistant, setup_chore, freezer: FrozenDateTimeFactory
) -> None:
    """The robot can fill up twice a day."""
    await setup_blank(setup_chore)
    await call(hass, "add_date", date="2026-01-06")
    assert (await call(hass, "complete")).state == "unknown"
    freezer.tick(timedelta(hours=3))
    assert (await call(hass, "add_date", date="2026-01-06")).state == "0"
    assert (await call(hass, "update_state")).state == "0"
    assert await calendar_dates(hass) == ["2026-01-06"]
    freezer.tick(timedelta(hours=1))
    assert (await call(hass, "complete")).state == "unknown"


async def test_remove_date(
    hass: HomeAssistant, setup_chore, caplog: pytest.LogCaptureFixture
) -> None:
    """A date can be removed, by default the next one, and added again."""
    await setup_blank(setup_chore)
    for day in ("2026-01-06", "2026-01-08", "2026-01-10"):
        await call(hass, "add_date", date=day)
    assert (await call(hass, "remove_date", date="2026-01-08")).state == "0"
    assert await calendar_dates(hass) == ["2026-01-06", "2026-01-10"]
    assert (await call(hass, "remove_date")).state == "4"
    assert (await call(hass, "remove_date")).state == "unknown"
    assert await calendar_dates(hass) == []

    await call(hass, "remove_date", date="2026-01-08")
    assert "2026-01-08 is not a date of Test chore" in caplog.text
    assert (await call(hass, "add_date", date="2026-01-08")).state == "2"


async def test_offset_date(hass: HomeAssistant, setup_chore) -> None:
    """A date can be moved, more than once, and then removed or completed."""
    await setup_blank(setup_chore)
    await call(hass, "add_date", date="2026-01-06")
    await call(hass, "add_date", date="2026-01-20")
    state = await call(hass, "offset_date", date="2026-01-06", offset=3)
    assert state.state == "3"
    assert await calendar_dates(hass) == ["2026-01-09", "2026-01-20"]
    state = await call(hass, "offset_date", date="2026-01-09", offset=-4)
    assert state.state == "-1"
    assert (await call(hass, "complete")).state == "14"
    assert (await call(hass, "remove_date")).state == "unknown"


async def test_leftover_options_do_not_hide_dates(
    hass: HomeAssistant, setup_chore
) -> None:
    """Options of an earlier frequency do not apply to added dates."""
    await setup_blank(
        setup_chore, start_date="2026-06-01", first_month="jun", last_month="aug"
    )
    assert (await call(hass, "add_date", date="2026-01-08")).state == "2"
    assert await calendar_dates(hass) == ["2026-01-08"]


async def test_restart(
    hass: HomeAssistant, setup_chore, freezer: FrozenDateTimeFactory
) -> None:
    """Added dates are restored; a completed one stays completed."""
    mock_restore_cache(
        hass,
        [
            State(
                ENTITY,
                "0",
                {
                    "next_due_date": "2026-01-06",
                    "last_completed": "2026-01-06T09:00:00+00:00",
                    "overdue": False,
                    "overdue_days": 0,
                    # Added after the completion of the same day.
                    "add_dates": "2026-01-06 2026-01-12",
                },
            )
        ],
    )
    hass.set_state(CoreState.starting)
    await setup_blank(setup_chore)
    assert hass.states.get(ENTITY).state == "0"
    hass.set_state(CoreState.running)

    freezer.move_to("2026-01-07 08:00:00")
    state = await poll(hass)
    assert state.state == "-1"
    assert state.attributes["add_dates"] == "2026-01-06 2026-01-12"
    assert await calendar_dates(hass) == ["2026-01-06", "2026-01-12"]
    assert (await call(hass, "complete")).state == "5"


async def test_reload_after_completion(hass: HomeAssistant, setup_chore) -> None:
    """Saving the options keeps the dates and does not revive completed ones."""
    entry = await setup_blank(setup_chore)
    await call(hass, "add_date", date="2026-01-06")
    await call(hass, "complete")
    for expected in ("unknown", "4"):
        hass.config_entries.async_update_entry(
            entry, options={**entry.options, "forecast_dates": len(expected)}
        )
        await hass.async_block_till_done()
        assert (await poll(hass)).state == expected
        await call(hass, "add_date", date="2026-01-10")


async def test_event_contains_added_dates(
    hass: HomeAssistant, setup_chore, freezer: FrozenDateTimeFactory
) -> None:
    """The loaded event is sent once a day and lists the added dates."""
    await setup_blank(setup_chore)
    await call(hass, "add_date", date="2026-01-06")
    events = async_capture_events(hass, "chore_helper_loaded")
    freezer.move_to("2026-01-07 00:01:00")
    await poll(hass)
    await poll(hass)
    assert [event.data for event in events] == [
        {"entity_id": ENTITY, "due_dates": ["2026-01-06"]}
    ]


@pytest.mark.parametrize("frequency", ["blank", "every-n-days"])
async def test_manual_update(
    hass: HomeAssistant, setup_chore, freezer: FrozenDateTimeFactory, frequency: str
) -> None:
    """With manual update, a new day only shows after update_state.

    Until then, the event is repeated at each poll.
    """
    await setup_chore(frequency=frequency, manual_update=True, start_date="2026-01-12")
    if frequency == "blank":
        await call(hass, "add_date", date="2026-01-12")
    assert (await call(hass, "update_state")).state == "6"

    events = async_capture_events(hass, "chore_helper_loaded")
    freezer.move_to("2026-01-07 08:00:00")
    assert (await poll(hass)).state == "6"
    assert (await poll(hass)).state == "6"
    assert len(events) >= 2
    assert (await call(hass, "update_state")).state == "5"
    events.clear()
    await poll(hass)
    assert events == []


EXAMPLE_DUE_TODAY = """
alias: "Vacuum: bin is full"
triggers:
  - trigger: numeric_state
    entity_id: sensor.vacuum_hours_since_emptied
    above: 5
conditions:
  - condition: template
    value_template: >
      {{ now().date() | string not in
         (state_attr('sensor.test_chore', 'add_dates') or '') }}
actions:
  - action: chore_helper.add_date
    target:
      entity_id: sensor.test_chore
    data:
      date: "{{ now().date() }}"
"""

EXAMPLE_LOADED_EVENT = """
alias: "Schedule the month-end chore"
triggers:
  - trigger: event
    event_type: chore_helper_loaded
    event_data:
      entity_id: sensor.test_chore
actions:
  - variables:
      chore: sensor.test_chore
      due: >
        {% set next_month = (now().replace(day=28) + timedelta(days=4)) %}
        {% set last_day = next_month - timedelta(days=next_month.day) %}
        {{ (last_day - timedelta(days=[last_day.weekday() - 4, 0] | max)).date() }}
  - if:
      - condition: template
        value_template: >
          {{ due >= now().date() | string
             and due not in (state_attr(chore, 'add_dates') or '')
             and due != (state_attr(chore, 'last_completed') | string)[:10] }}
    then:
      - action: chore_helper.add_date
        target:
          entity_id: "{{ chore }}"
        data:
          date: "{{ due }}"
  - action: chore_helper.update_state
    target:
      entity_id: "{{ chore }}"
"""


async def test_documented_example_due_today(hass: HomeAssistant, setup_chore) -> None:
    """The first example of the documentation works."""
    await setup_blank(setup_chore)
    assert await async_setup_component(
        hass, "automation", {"automation": parse_yaml(EXAMPLE_DUE_TODAY)}
    )
    hours = "sensor.vacuum_hours_since_emptied"
    hass.states.async_set(hours, "4.9")
    await hass.async_block_till_done()
    assert (await poll(hass)).state == "unknown"
    hass.states.async_set(hours, "5.1")
    await hass.async_block_till_done()
    assert (await poll(hass)).state == "0"
    assert (await call(hass, "complete")).state == "unknown"


async def test_documented_example_loaded_event(
    hass: HomeAssistant, setup_chore, freezer: FrozenDateTimeFactory
) -> None:
    """The second example of the documentation works over a month."""
    assert await async_setup_component(
        hass, "automation", {"automation": parse_yaml(EXAMPLE_LOADED_EVENT)}
    )
    await setup_blank(setup_chore, manual_update=True)
    await poll(hass)
    # January 31st, 2026 is a Saturday.
    state = await poll(hass)
    assert state.state == "24"
    assert state.attributes["next_due_date"] == date(2026, 1, 30)

    events = async_capture_events(hass, "chore_helper_loaded")
    freezer.move_to("2026-01-30 08:00:00")
    await poll(hass)
    assert (await poll(hass)).state == "0"
    assert len(events) == 1
    assert (await call(hass, "complete")).state == "unknown"

    freezer.move_to("2026-01-31 08:00:00")
    await poll(hass)
    assert (await poll(hass)).state == "unknown"
    freezer.move_to("2026-02-01 08:00:00")
    await poll(hass)
    state = await poll(hass)
    assert state.attributes["next_due_date"] == date(2026, 2, 27)
    assert isinstance(state.attributes["last_completed"], datetime)
