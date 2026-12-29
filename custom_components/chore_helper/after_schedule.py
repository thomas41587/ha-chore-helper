"""Date calculations for "after" chores that were completed at least once."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, timedelta

# A chosen day can miss a short season (e.g. the 5th Saturday of February)
MAX_SEASONS = 5


def find_after_date(
    day1: date,
    earliest: date,
    first_match: Callable[[date], date],
    add_period: Callable[[date], date],
    move_to_range: Callable[[date], date],
) -> date:
    """Return the first date from day1 on, starting from the earliest date.

    Later dates assume that the chore is completed on each due date.
    """

    def in_season(day: date) -> date:
        for _ in range(MAX_SEASONS):
            match = first_match(move_to_range(day))
            if (day := move_to_range(match)) == match:
                break
        return match

    candidate = in_season(earliest)
    while candidate < day1:
        candidate = in_season(max(add_period(candidate), candidate + timedelta(days=1)))
    return candidate
