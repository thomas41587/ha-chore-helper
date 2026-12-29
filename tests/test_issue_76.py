"""Tests for issue #76: "after" chores are scheduled from their completion."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_component import async_update_entity
from pytest_homeassistant.common import async_capture_events

ENTITY_ID = "sensor.test_chore"


async def _complete(hass: HomeAssistant, last_completed: str | None = None) -> None:
    """Complete the chore, without giving the sensor a chance to poll."""
    data = {"entity_id": ENTITY_ID}
    if last_completed is not None:
        data["last_completed"] = last_completed
    await hass.services.async_call("chore_helper", "complete", data, blocking=True)


def _next_date(hass: HomeAssistant) -> str | None:
    """Return the next due date from the state machine as text."""
    value = hass.states.get(ENTITY_ID).attributes["next_due_date"]
    return value.isoformat() if isinstance(value, date) else value


@pytest.mark.freeze_time("2024-10-18 18:00:00")
async def test_reported_case(hass: HomeAssistant, setup_chore, freezer) -> None:
    """Due on 14 Oct, completed on 18 Oct: due again on 25 Oct, at once."""
    await setup_chore(
        frequency="after-n-days", period=7, start_date="2024-10-14", hidden=True
    )
    assert _next_date(hass) == "2024-10-14"

    await _complete(hass)
    state = hass.states.get(ENTITY_ID)
    assert _next_date(hass) == "2024-10-25"
    assert state.state == "7"
    assert state.attributes["overdue"] is False

    # The daily recalculation agrees
    freezer.move_to("2024-10-19 18:00:00")
    await async_update_entity(hass, ENTITY_ID)
    assert _next_date(hass) == "2024-10-25"


SEASON = {"first_month": "apr", "last_month": "nov"}
FIRST_SATURDAY = {"chore_day": "sat", "weekday_order_number": "1"}


@pytest.mark.parametrize(
    ("unit", "period", "options", "completed", "expected"),
    [
        # Days: early, on time, late
        ("days", 7, {"start_date": "2026-01-12"}, "2026-01-10", "2026-01-17"),
        ("days", 7, {"start_date": "2026-01-12"}, "2026-01-12", "2026-01-19"),
        ("days", 7, {"start_date": "2026-01-12"}, "2026-01-15", "2026-01-22"),
        # Never before the configured start date
        ("days", 7, {"start_date": "2026-01-20"}, "2026-01-06", "2026-01-20"),
        # Weeks without a weekday
        ("weeks", 2, {}, "2026-01-14", "2026-01-28"),
        # Weeks with a weekday: that weekday, at least N weeks later
        ("weeks", 2, {"chore_day": "sat"}, "2026-01-08", "2026-01-24"),
        ("weeks", 2, {"chore_day": "sat"}, "2026-01-10", "2026-01-24"),
        ("weeks", 2, {"chore_day": "sat"}, "2026-01-11", "2026-01-31"),
        ("weeks", 3, {"chore_day": "mon"}, "2026-01-06", "2026-02-02"),
        # Across a year with 53 ISO weeks
        ("weeks", 2, {"chore_day": "sat"}, "2026-12-20", "2027-01-09"),
        # Months without a day
        ("months", 6, {}, "2026-03-10", "2026-09-10"),
        ("months", 12, {}, "2026-03-10", "2027-03-10"),
        ("months", 1, {}, "2026-01-31", "2026-02-28"),
        # Months with a day of the month
        ("months", 2, {"day_of_month": 15}, "2026-01-14", "2026-03-15"),
        ("months", 2, {"day_of_month": 15}, "2026-01-15", "2026-03-15"),
        ("months", 2, {"day_of_month": 15}, "2026-01-20", "2026-03-15"),
        ("months", 1, {"day_of_month": 31}, "2026-01-31", "2026-02-28"),
        # Months with an nth weekday: on time is one month, not two
        ("months", 1, FIRST_SATURDAY, "2026-07-02", "2026-08-01"),
        ("months", 1, FIRST_SATURDAY, "2026-07-04", "2026-08-01"),
        ("months", 1, FIRST_SATURDAY, "2026-07-20", "2026-09-05"),
        (
            "months",
            1,
            {"chore_day": "sat", "weekday_order_number": "-1"},
            "2026-12-26",
            "2027-01-30",
        ),
        (
            "months",
            2,
            {**FIRST_SATURDAY, "due_date_offset": 2},
            "2026-01-05",
            "2026-03-09",
        ),
        (
            "months",
            1,
            {**FIRST_SATURDAY, "force_week_order_numbers": True},
            "2026-08-01",
            "2026-09-05",
        ),
        (
            "months",
            3,
            {"chore_day": "mon", "weekday_order_number": "-2"},
            "2026-11-23",
            "2027-02-15",
        ),
        # Years
        ("years", 1, {}, "2026-03-10", "2027-03-10"),
        ("years", 2, {"date": "06/15"}, "2026-06-10", "2028-06-15"),
        ("years", 2, {"date": "06/15"}, "2026-06-15", "2028-06-15"),
        ("years", 2, {"date": "06/15"}, "2026-06-20", "2028-06-15"),
        # A few days late does not skip a year or month
        ("years", 1, {"date": "05/01"}, "2026-05-05", "2027-05-01"),
        ("years", 1, {"date": "05/01"}, "2026-04-20", "2027-05-01"),
        ("months", 1, {"day_of_month": 15}, "2026-01-17", "2026-02-15"),
        ("years", 1, {"date": "02/29"}, "2026-02-28", "2027-02-28"),
        # First and last month: the first possible date of the next season
        ("days", 14, SEASON, "2026-11-25", "2027-04-01"),
        ("weeks", 2, {**SEASON, "chore_day": "sat"}, "2026-11-21", "2027-04-03"),
        ("months", 12, SEASON, "2026-12-05", "2028-04-01"),
        ("months", 1, {**SEASON, "day_of_month": 15}, "2026-11-10", "2027-04-15"),
    ],
)
async def test_next_date_after_completion(
    hass: HomeAssistant,
    setup_chore,
    freezer,
    unit: str,
    period: int,
    options: dict[str, Any],
    completed: str,
    expected: str,
) -> None:
    """The next date depends on the completion, whenever that was entered."""
    freezer.move_to(f"{completed} 20:00:00")
    # Hidden, because the calendar leaves a timer for the next event
    await setup_chore(
        frequency=f"after-n-{unit}", period=period, hidden=True, **options
    )
    await _complete(hass)
    assert _next_date(hass) == expected

    # Entered 10 days late
    freezer.tick(10 * 24 * 3600)
    await _complete(hass, f"{completed} 09:00:00")
    assert _next_date(hass) == expected


@pytest.mark.freeze_time("2026-02-20 20:00:00")
async def test_backdated_completion_can_be_overdue(
    hass: HomeAssistant, setup_chore
) -> None:
    """A completion long ago leaves the chore overdue."""
    await setup_chore(frequency="after-n-weeks", period=2, chore_day="sat")
    await _complete(hass, "2026-01-08 09:00:00")
    state = hass.states.get(ENTITY_ID)
    assert _next_date(hass) == "2026-01-24"
    assert state.state == "-27"
    assert state.attributes["overdue_days"] == 27


@pytest.mark.parametrize(
    ("options", "expected"),
    [
        (
            {"frequency": "after-n-weeks", "period": 2, "chore_day": "sat"},
            ["2027-01-02", "2027-01-16", "2027-01-30"],
        ),
        (
            {"frequency": "after-n-months", "period": 1, **FIRST_SATURDAY},
            ["2027-02-06", "2027-03-06", "2027-04-03"],
        ),
        (
            {"frequency": "after-n-years", "period": 2},
            ["2028-12-19", "2030-12-19", "2032-12-19"],
        ),
    ],
)
@pytest.mark.freeze_time("2026-12-19 20:00:00")
async def test_forecast(
    hass: HomeAssistant, setup_chore, options: dict[str, Any], expected: list[str]
) -> None:
    """The forecast assumes that every chore is completed on time."""
    await setup_chore(forecast_dates=2, **options)
    events = async_capture_events(hass, "chore_helper_loaded")
    await _complete(hass)
    await hass.async_block_till_done()
    assert [event.data["due_dates"] for event in events] == [expected]


@pytest.mark.freeze_time("2026-01-15 20:00:00")
async def test_manual_update(hass: HomeAssistant, setup_chore, freezer) -> None:
    """Completing updates a manual_update chore, polling still does not."""
    await setup_chore(
        frequency="after-n-days", period=7, manual_update=True, hidden=True
    )
    assert _next_date(hass) is None
    events = async_capture_events(hass, "chore_helper_loaded")
    await _complete(hass)
    await hass.async_block_till_done()
    assert _next_date(hass) == "2026-01-22"
    assert len(events) == 1

    freezer.move_to("2026-01-16 20:00:00")
    await async_update_entity(hass, ENTITY_ID)
    await hass.async_block_till_done()
    assert len(events) == 2
    assert hass.states.get(ENTITY_ID).state == "7"


@pytest.mark.freeze_time("2026-01-15 20:00:00")
async def test_blank_chore(hass: HomeAssistant, setup_chore) -> None:
    """Completing a blank chore only stores the completion."""
    await setup_chore(frequency="blank")
    events = async_capture_events(hass, "chore_helper_loaded")
    await _complete(hass)
    await hass.async_block_till_done()
    state = hass.states.get(ENTITY_ID)
    assert state.attributes["last_completed"] is not None
    assert _next_date(hass) is None
    assert not events
