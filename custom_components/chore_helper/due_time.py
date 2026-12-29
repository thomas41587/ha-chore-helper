"""Calculate with the time of day at which a chore is due."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta

import homeassistant.util.dt as dt_util

from . import helpers

EVENT_DURATION = timedelta(minutes=30)


def due_datetime(day: date, due_time: time) -> datetime:
    """Return the local datetime at which a chore is due.

    A time skipped by a daylight saving change moves to the first valid time
    after it (02:30 becomes 03:30). Of a repeated time, the first one counts.
    """
    local = datetime.combine(day, due_time, dt_util.get_default_time_zone())
    # The conversion to UTC and back replaces a time that does not exist.
    return dt_util.as_local(dt_util.as_utc(local))


def has_passed(moment: datetime) -> bool:
    """Return whether the moment is now or in the past.

    Compare in UTC: Python compares two datetimes of the same time zone by their
    clock time, which is wrong in the hour that is repeated in autumn.
    """
    return dt_util.as_utc(helpers.now()) >= dt_util.as_utc(moment)


def event_period(
    day: date, due_time: time | None
) -> tuple[date, date] | tuple[datetime, datetime]:
    """Return start and end of the calendar event: all day without a due time."""
    if due_time is None:
        return day, day + timedelta(days=1)
    start = due_datetime(day, due_time)
    return start, start + EVENT_DURATION
