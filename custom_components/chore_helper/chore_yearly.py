"""Entity for a yearly chore."""

from __future__ import annotations

from calendar import monthrange
from datetime import date

from dateutil.relativedelta import relativedelta
from homeassistant.config_entries import ConfigEntry

from . import const, helpers
from .chore import Chore


class YearlyChore(Chore):
    """Chore every year."""

    __slots__ = (
        "_period",
        "_date",
    )

    def __init__(self, config_entry: ConfigEntry) -> None:
        """Read parameters specific for Yearly Chore Frequency."""
        super().__init__(config_entry)
        config = config_entry.options
        self._period = helpers.to_period(config.get(const.CONF_PERIOD))
        due_date = config.get(const.CONF_DATE, None)
        self._date = due_date if due_date is not None and due_date != "0" else None

    def _add_period_offset(self, start_date: date) -> date:
        """Add the period, used for "after" chores.

        With a chosen date, start looking half a year earlier. That finds the due date
        closest to the full period, so completing a chore late does not skip a year.
        """
        earliest = start_date + relativedelta(years=self._period)
        return earliest - relativedelta(months=6) if self._date else earliest

    def _due_date(self, year: int, start_date: date) -> date:
        """Return the due date in a year, 28 February if there is no 29th."""
        if self._date:
            month, day = (int(part) for part in self._date.split("/"))
        else:
            month, day = start_date.month, start_date.day
        return date(year, month, min(day, monthrange(year, month)[1]))

    def _first_match(self, day: date) -> date:
        """Find the first chosen month and day from day on."""
        if not self._date:
            return day
        match = self._due_date(day.year, day)
        return match if match >= day else self._due_date(day.year + 1, day)

    def _find_candidate_date(self, day1: date) -> date | None:
        """Calculate possible date, for yearly frequency."""
        start_date = self._calculate_schedule_start_date()
        day1 = self.calculate_day1(day1, start_date)
        first_year = start_date.year
        if (
            self._frequency.startswith("after-")
            and self.last_completed is not None
            and self._due_date(first_year, start_date) < start_date
        ):
            first_year += 1  # First due date once the period is over
        year = day1.year
        if self._due_date(year, start_date) < day1:
            year += 1
        year += (first_year - year) % self._period
        return self._due_date(year, start_date)
