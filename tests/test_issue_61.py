"""Chores every or after X weeks, months or years always get a due date (#61)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from itertools import pairwise
from typing import Any

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_component import async_update_entity
from pytest_homeassistant.common import MockConfigEntry

from custom_components.chore_helper import const, helpers
from custom_components.chore_helper.chore import Chore
from custom_components.chore_helper.chore_daily import DailyChore
from custom_components.chore_helper.chore_monthly import MonthlyChore
from custom_components.chore_helper.chore_weekly import WeeklyChore
from custom_components.chore_helper.chore_yearly import YearlyChore

pytestmark = pytest.mark.freeze_time("2026-03-10 12:00:00")

MONTHS = [option["value"] for option in const.MONTH_OPTIONS]

# As stored by the UI: numbers are floats, "None" choices are stored as None.
MONTHLY_MODES: dict[str, dict[str, Any]] = {
    "start day": {"day_of_month": None, "chore_day": None},
    "day 1": {"day_of_month": 1.0},
    "day 31": {"day_of_month": 31.0},
    "no order": {"chore_day": "fri", "weekday_order_number": None},
    **{
        f"{'week' if force else 'weekday'} {order} {day}": {
            "chore_day": day,
            "weekday_order_number": order,
            "force_week_order_numbers": force,
        }
        for force in (False, True)
        for order in ("1", "5", "-1", "-4")
        for day in ("mon", "sun")
    },
}


def schedule(
    cls: type[Chore], frequency: str, completed: date | None = None, **options: Any
) -> list[date]:
    """Return the dates a chore calculates."""
    chore = cls(
        MockConfigEntry(
            domain=const.DOMAIN,
            title="Test",
            options={
                "frequency": frequency,
                "period": 1.0,
                "start_date": "2026-01-15",
                "forecast_dates": 10.0,
                **options,
            },
        )
    )
    if completed is not None:
        chore.last_completed = datetime(
            completed.year, completed.month, completed.day, 9, tzinfo=UTC
        )
    return list(chore.chore_schedule())


@pytest.mark.parametrize(
    ("frequency", "period"),
    [
        ("every-n-months", 3.0),
        ("every-n-months", 4.0),
        ("every-n-months", 6.0),
        ("every-n-months", 12.0),
        ("after-n-months", 6.0),
        ("after-n-months", 12.0),
        ("every-n-years", 1.0),
        ("after-n-years", 2.0),
    ],
)
async def test_sensor_has_due_date(
    hass: HomeAssistant, setup_chore, freezer, frequency: str, period: float
) -> None:
    """The sensor has a due date before and after it is completed."""
    await setup_chore(
        frequency=frequency,
        period=period,
        start_date="2026-01-31",
        day_of_month=10.0 if "months" in frequency else None,
        weekday_order_number=None,
        due_date_offset=None,
        hidden=True,  # No calendar, its timer would outlive the test
    )
    assert hass.states.get("sensor.test_chore").attributes["next_due_date"]
    await hass.services.async_call(
        "chore_helper", "complete", {"entity_id": "sensor.test_chore"}, blocking=True
    )
    freezer.move_to("2026-03-11 12:00:00")
    await async_update_entity(hass, "sensor.test_chore")
    await hass.async_block_till_done()
    state = hass.states.get("sensor.test_chore")
    assert state.attributes["next_due_date"] > date(2026, 3, 10)
    assert state.state != "unknown"


@pytest.mark.parametrize("mode", MONTHLY_MODES)
@pytest.mark.parametrize("frequency", ["every-n-months", "after-n-months"])
def test_monthly_matrix(frequency: str, mode: str) -> None:
    """Every period, mode and range gives rising dates in the range."""
    for period in (1, 2, 3, 5, 6, 10, 11, 12, 13):
        for first, last in ((1, 12), (7, 7), (11, 2)):
            for offset in (None, -7.0, 7.0):
                for completed in (None, date(2026, 1, 31)):
                    case = (period, first, last, offset, completed)
                    dates = schedule(
                        MonthlyChore,
                        frequency,
                        completed,
                        period=float(period),
                        first_month=MONTHS[first - 1],
                        last_month=MONTHS[last - 1],
                        due_date_offset=offset,
                        **MONTHLY_MODES[mode],
                    )
                    assert len(dates) == 11, case
                    assert all(a < b for a, b in pairwise(dates)), case
                    if first <= last:
                        allowed = set(range(first, last + 1))
                    else:
                        allowed = {*range(first, 13), *range(1, last + 1)}
                    assert {d.month for d in dates} <= allowed, case


@pytest.mark.parametrize("period", [*range(1, 14), 18, 24])
def test_every_n_months_spacing(period: int) -> None:
    """Dates are exactly the period apart, also over new year."""
    dates = schedule(MonthlyChore, "every-n-months", period=float(period))
    months = [d.year * 12 + d.month for d in dates]
    assert dates[0] == date(2026, 1, 15)
    assert {b - a for a, b in pairwise(months)} == {period}


def test_day_31_uses_last_day_of_short_months() -> None:
    """Day 31 falls on the last day of shorter months."""
    dates = schedule(MonthlyChore, "every-n-months", day_of_month=31.0)
    assert dates[:4] == [
        date(2026, 1, 31),
        date(2026, 2, 28),
        date(2026, 3, 31),
        date(2026, 4, 30),
    ]


def test_every_12_months_completed_in_due_month() -> None:
    """A chore every 12 months moves on to next year."""
    dates = schedule(
        MonthlyChore,
        "every-n-months",
        date(2026, 3, 10),
        period=12.0,
        start_date="2025-03-05",
    )
    assert dates[0] == date(2027, 3, 5)


def test_after_months_first_day_after_period() -> None:
    """An after chore is due on the matching day closest to the full period."""
    dates = schedule(
        MonthlyChore, "after-n-months", date(2026, 3, 5), period=6.0, day_of_month=1.0
    )
    assert dates[:2] == [date(2026, 9, 1), date(2027, 3, 1)]


@pytest.mark.parametrize(
    ("completed", "due"),
    [
        (date(2026, 1, 31), date(2026, 2, 28)),  # on time
        (date(2026, 2, 1), date(2026, 2, 28)),  # a day late: February is still due
        (date(2026, 2, 27), date(2026, 3, 31)),  # a day early
    ],
)
def test_every_month_completed_around_month_end(completed: date, due: date) -> None:
    """A completion counts for the closest due date."""
    dates = schedule(MonthlyChore, "every-n-months", completed, day_of_month=31.0)
    assert dates[0] == due


def test_after_months_waits_for_range() -> None:
    """An after chore outside its months is due when the range starts."""
    dates = schedule(
        MonthlyChore,
        "after-n-months",
        date(2026, 9, 6),
        period=4.0,
        first_month="jul",
        last_month="dec",
        forecast_dates=0.0,
    )
    assert dates == [date(2027, 7, 1)]


@pytest.mark.parametrize("year", range(2020, 2032))
@pytest.mark.parametrize("weekday", range(7))
def test_last_weekday_of_month(year: int, weekday: int) -> None:
    """The last weekday is right in January and December too."""
    for month in range(1, 13):
        first = date(year, month, 1)
        found = MonthlyChore.nth_weekday_date(-1, first, weekday)
        assert (found.month, found.weekday()) == (month, weekday)
        assert (found + timedelta(days=7)).month != month


@pytest.mark.parametrize("frequency", ["every-n-years", "after-n-years"])
@pytest.mark.parametrize("period", range(1, 6))
@pytest.mark.parametrize("due", [None, "02/29", "07/28"])
@pytest.mark.parametrize("completed", [None, date(2026, 3, 10)])
def test_yearly(
    frequency: str, period: int, due: str | None, completed: date | None
) -> None:
    """Yearly chores are the period apart, 29 February included."""
    dates = schedule(
        YearlyChore,
        frequency,
        completed,
        period=float(period),
        start_date="2024-02-29",
        date=due,
    )
    assert len(dates) == 11
    assert {b.year - a.year for a, b in pairwise(dates)} == {period}


def test_29_february_can_be_entered() -> None:
    """The form accepts 29 February."""
    assert helpers.month_day_text("02/29") == "02/29"


@pytest.mark.parametrize("period", [1, 2, 3, 5, 26, 52, 53, 100])
@pytest.mark.parametrize("chore_day", [None, "mon", "sun"])
@pytest.mark.parametrize("start", ["2020-12-28", "2024-12-31", "2026-01-15"])
def test_weekly_spacing(period: int, chore_day: str | None, start: str) -> None:
    """Weeks are counted over new year, also in years with 53 weeks."""
    dates = schedule(
        WeeklyChore,
        "every-n-weeks",
        period=float(period),
        chore_day=chore_day,
        start_date=start,
    )
    assert len(dates) == 11
    assert {(b - a).days for a, b in pairwise(dates)} == {period * 7}


def test_daily_float_period() -> None:
    """Daily chores accept the float the UI stores."""
    dates = schedule(DailyChore, "every-n-days", period=10.0)
    assert dates[:2] == [date(2026, 1, 15), date(2026, 1, 25)]
