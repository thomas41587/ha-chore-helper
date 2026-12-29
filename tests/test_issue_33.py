"""Issue #33: "every" chores are overdue the day after they were completed."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_component import async_update_entity

ENTITY_ID = "sensor.test_chore"

# Options, a due date, the due date after it.
EVERY = {
    "daily": (
        {"frequency": "every-n-days", "period": 1, "start_date": "2026-01-05"},
        date(2026, 1, 12),
        date(2026, 1, 13),
    ),
    "3 days": (
        {"frequency": "every-n-days", "period": 3, "start_date": "2026-01-05"},
        date(2026, 1, 20),
        date(2026, 1, 23),
    ),
    "weekly": (
        {
            "frequency": "every-n-weeks",
            "period": 1,
            "start_date": "2026-01-05",
            "chore_day": "sat",
        },
        date(2026, 1, 17),
        date(2026, 1, 24),
    ),
    "weekly on sunday": (
        {
            "frequency": "every-n-weeks",
            "period": 1,
            "start_date": "2026-01-05",
            "chore_day": "sun",
        },
        date(2026, 1, 18),
        date(2026, 1, 25),
    ),
    "2 weeks": (
        {
            "frequency": "every-n-weeks",
            "period": 2,
            "start_date": "2026-01-05",
            "chore_day": "sat",
        },
        date(2026, 1, 24),
        date(2026, 2, 7),
    ),
    "monthly": (
        {
            "frequency": "every-n-months",
            "period": 1,
            "start_date": "2026-01-05",
            "day_of_month": 15,
        },
        date(2026, 3, 15),
        date(2026, 4, 15),
    ),
    "monthly on the last day": (
        {"frequency": "every-n-months", "period": 1, "start_date": "2026-01-31"},
        date(2026, 3, 31),
        date(2026, 4, 30),
    ),
    "monthly on 2nd tuesday": (
        {
            "frequency": "every-n-months",
            "period": 1,
            "start_date": "2026-01-05",
            "chore_day": "tue",
            "weekday_order_number": 2,
        },
        date(2026, 3, 10),
        date(2026, 4, 14),
    ),
    # Every 3 months has no due date at all after a completion: see issue 61
    "2 months": (
        {
            "frequency": "every-n-months",
            "period": 2,
            "start_date": "2026-01-05",
            "day_of_month": 15,
        },
        date(2026, 3, 15),
        date(2026, 5, 15),
    ),
    "2 months, 2 days early": (
        {
            "frequency": "every-n-months",
            "period": 2,
            "start_date": "2026-01-05",
            "day_of_month": 1,
            "due_date_offset": -2,
        },
        date(2026, 2, 27),
        date(2026, 4, 29),
    ),
    "yearly": (
        {
            "frequency": "every-n-years",
            "period": 1,
            "start_date": "2026-01-05",
            "date": "06/15",
        },
        date(2026, 6, 15),
        date(2027, 6, 15),
    ),
    "2 years": (
        {
            "frequency": "every-n-years",
            "period": 2,
            "start_date": "2026-01-05",
            "date": "06/15",
        },
        date(2026, 6, 15),
        date(2028, 6, 15),
    ),
}
every = pytest.mark.parametrize(
    ("options", "due", "following"), EVERY.values(), ids=EVERY
)


async def go_to(hass: HomeAssistant, freezer: FrozenDateTimeFactory, day: date) -> None:
    """Move to noon (UTC) of the day and let the chore poll."""
    freezer.move_to(f"{day.isoformat()} 12:00:00+00:00")
    await async_update_entity(hass, ENTITY_ID)
    await hass.async_block_till_done()


async def call(hass: HomeAssistant, action: str, **data: Any) -> None:
    """Call a chore_helper action for the chore."""
    await hass.services.async_call(
        "chore_helper", action, {"entity_id": ENTITY_ID, **data}, blocking=True
    )
    await hass.async_block_till_done()


def check(hass: HomeAssistant, today: date, due: date) -> None:
    """Check the due date and everything derived from it."""
    state = hass.states.get(ENTITY_ID)
    days = (due - today).days
    assert state.attributes["next_due_date"] == due, f"on {today}"
    assert state.state == str(days)
    assert state.attributes["overdue"] is (days < 0)
    assert state.attributes["overdue_days"] == max(-days, 0)


@pytest.fixture(autouse=True)
async def utc(hass: HomeAssistant) -> None:
    """Keep the local date equal to the frozen date."""
    await hass.config.async_set_time_zone("UTC")


async def start(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    setup_chore,
    options: dict[str, Any],
    due: date,
) -> None:
    """Set up a chore whose previous due dates are done, so `due` is next."""
    freezer.move_to("2026-01-05 12:00:00+00:00")
    await setup_chore(hidden=True, **options)
    chore = hass.data["chore_helper"]["sensor"][ENTITY_ID]
    previous = [d for d in chore._due_dates if d < due]
    if previous:
        await go_to(hass, freezer, previous[-1])
        await call(hass, "complete")


@every
async def test_completed_on_due_day(
    hass: HomeAssistant, freezer, setup_chore, options, due, following
) -> None:
    """The next due date is shown from completion until it is due and missed."""
    await start(hass, freezer, setup_chore, options, due)
    await go_to(hass, freezer, due)
    check(hass, due, due)
    await call(hass, "complete")
    check(hass, due, following)
    for day in (
        due + timedelta(days=1),
        due + timedelta(days=2),
        following - timedelta(days=1),
        following,
        following + timedelta(days=1),
    ):
        if day > due and day <= following + timedelta(days=1):
            await go_to(hass, freezer, day)
            check(hass, day, following)


@every
async def test_not_completed(
    hass: HomeAssistant, freezer, setup_chore, options, due, following
) -> None:
    """A missed chore still becomes overdue."""
    await start(hass, freezer, setup_chore, options, due)
    for late in range(3):
        day = due + timedelta(days=late)
        await go_to(hass, freezer, day)
        check(hass, day, due)


# Without the chore due on the last day of the month: any completion counts for the
# month it is made in, so completing it on the 1st skips that month (not issue 33).
@pytest.mark.parametrize(
    ("options", "due", "following"),
    [value for key, value in EVERY.items() if key != "monthly on the last day"],
    ids=[key for key in EVERY if key != "monthly on the last day"],
)
async def test_completed_late(
    hass: HomeAssistant, freezer, setup_chore, options, due, following
) -> None:
    """Completing a day late moves to the first due date after completion."""
    await start(hass, freezer, setup_chore, options, due)
    late = due + timedelta(days=1)
    if following == late:  # daily: the late completion also covers today
        following += timedelta(days=1)
    await go_to(hass, freezer, late)
    check(hass, late, due)
    await call(hass, "complete")
    check(hass, late, following)
    for day in (late + timedelta(days=1), following, following + timedelta(days=1)):
        await go_to(hass, freezer, day)
        check(hass, day, following)


@every
async def test_backdated_completion(
    hass: HomeAssistant, freezer, setup_chore, options, due, following
) -> None:
    """Completing for yesterday's due day the day after clears the overdue state."""
    await start(hass, freezer, setup_chore, options, due)
    day = due + timedelta(days=1)
    await go_to(hass, freezer, day)
    check(hass, day, due)
    await call(hass, "complete", last_completed=f"{due.isoformat()} 18:00:00")
    check(hass, day, following)
    await go_to(hass, freezer, day + timedelta(days=1))
    check(hass, day + timedelta(days=1), following)


@pytest.mark.parametrize(
    ("options", "due"),
    [
        (options, due)
        for options, due, _ in EVERY.values()
        if options["frequency"] != "every-n-months" and options["period"] > 1
    ],
)
async def test_completed_before_due_day(
    hass: HomeAssistant, freezer, setup_chore, options, due
) -> None:
    """Completing early does not count for the coming due date, as before."""
    await start(hass, freezer, setup_chore, options, due)
    early = due - timedelta(days=1)
    await go_to(hass, freezer, early)
    await call(hass, "complete")
    check(hass, early, due)
    await go_to(hass, freezer, due)
    check(hass, due, due)
    await go_to(hass, freezer, due + timedelta(days=1))
    check(hass, due + timedelta(days=1), due)


async def test_added_date_completed(hass: HomeAssistant, freezer, setup_chore) -> None:
    """A date added by hand is done once it is completed, too."""
    freezer.move_to("2026-01-05 12:00:00+00:00")
    await setup_chore(hidden=True)  # every 7 days from 2026-01-05
    await call(hass, "complete")
    await call(hass, "add_date", date="2026-01-08")
    # Keeps the list from becoming empty, which makes updates fail: see issue 63
    await call(hass, "add_date", date="2026-06-01")
    await go_to(hass, freezer, date(2026, 1, 8))
    check(hass, date(2026, 1, 8), date(2026, 1, 8))
    await call(hass, "complete")
    await go_to(hass, freezer, date(2026, 1, 9))
    check(hass, date(2026, 1, 9), date(2026, 1, 12))


@pytest.mark.parametrize("offset", [-2, 2])
async def test_offset_without_date(
    hass: HomeAssistant, freezer, setup_chore, offset
) -> None:
    """offset_date moves the next due date, which is then completed."""
    freezer.move_to("2026-01-05 12:00:00+00:00")
    await setup_chore(hidden=True)
    await call(hass, "complete")
    await go_to(hass, freezer, date(2026, 1, 6))
    await call(hass, "offset_date", offset=offset)
    assert (
        hass.states.get(ENTITY_ID).attributes["offset_dates"] == f"2026-01-12:{offset}"
    )
    # Keeps the list from becoming empty, which makes updates fail: see issue 63
    await call(hass, "offset_date", offset=1, date="2026-06-01")
    due = date(2026, 1, 12) + timedelta(days=offset)
    await go_to(hass, freezer, due)
    check(hass, due, due)
    await call(hass, "complete")
    for late in range(1, 4):
        day = due + timedelta(days=late)
        await go_to(hass, freezer, day)
        check(hass, day, date(2026, 1, 19))


# Recorded with the code before the fix. Due 2026-01-12, completed 1 day early, on time
# and 1 day late: the due date on the day of completion and on the two days after it.
AFTER = [
    ("after-n-days", 3, -1, ["2026-01-12", "2026-01-14", "2026-01-14"]),
    ("after-n-days", 3, 0, ["2026-01-15", "2026-01-15", "2026-01-15"]),
    ("after-n-days", 3, 1, ["2026-01-15", "2026-01-16", "2026-01-16"]),
    ("after-n-weeks", 2, -1, ["2026-01-12", "2026-01-25", "2026-01-25"]),
    ("after-n-weeks", 2, 0, ["2026-01-26", "2026-01-26", "2026-01-26"]),
    ("after-n-weeks", 2, 1, ["2026-01-26", "2026-01-27", "2026-01-27"]),
    ("after-n-months", 2, -1, ["2026-01-12", "2026-03-11", "2026-03-11"]),
    ("after-n-months", 2, 0, ["2026-03-12", "2026-03-12", "2026-03-12"]),
    ("after-n-months", 2, 1, ["2026-03-12", "2026-03-13", "2026-03-13"]),
    ("after-n-years", 1, -1, ["2026-01-12", "2027-01-11", "2027-01-11"]),
    ("after-n-years", 1, 0, ["2027-01-12", "2027-01-12", "2027-01-12"]),
    ("after-n-years", 1, 1, ["2027-01-12", "2027-01-13", "2027-01-13"]),
]


@pytest.mark.parametrize(("frequency", "period", "shift", "expected"), AFTER)
async def test_after_chores_unchanged(
    hass: HomeAssistant, freezer, setup_chore, frequency, period, shift, expected
) -> None:
    """The fix does not change "after" chores."""
    freezer.move_to("2026-01-05 12:00:00+00:00")
    await setup_chore(
        hidden=True, frequency=frequency, period=period, start_date="2026-01-12"
    )
    done = date(2026, 1, 12) + timedelta(days=shift)
    await go_to(hass, freezer, done)
    await call(hass, "complete")
    seen = [str(hass.states.get(ENTITY_ID).attributes["next_due_date"])]
    for later in (1, 2):
        await go_to(hass, freezer, done + timedelta(days=later))
        seen.append(str(hass.states.get(ENTITY_ID).attributes["next_due_date"]))
    assert seen == expected


async def test_after_chore_backdated_unchanged(
    hass: HomeAssistant, freezer, setup_chore
) -> None:
    """Backdating an "after" chore gives the same dates as before the fix."""
    freezer.move_to("2026-01-05 12:00:00+00:00")
    await setup_chore(
        hidden=True, frequency="after-n-days", period=3, start_date="2026-01-06"
    )
    await go_to(hass, freezer, date(2026, 1, 13))
    await call(hass, "complete", last_completed="2026-01-12 18:00:00")
    check(hass, date(2026, 1, 13), date(2026, 1, 12))
    await go_to(hass, freezer, date(2026, 1, 14))
    check(hass, date(2026, 1, 14), date(2026, 1, 15))
