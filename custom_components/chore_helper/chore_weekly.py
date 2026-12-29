"""Entity for a weekly chore."""

from __future__ import annotations

from datetime import date, timedelta

from dateutil.relativedelta import relativedelta
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import WEEKDAYS

from . import const, helpers
from .chore import Chore


class WeeklyChore(Chore):
    """Chore every n weeks, odd weeks or even weeks."""

    __slots__ = "_chore_day", "_first_week", "_period"

    def __init__(self, config_entry: ConfigEntry) -> None:
        """Read parameters specific for Weekly Chore Frequency."""
        super().__init__(config_entry)
        config = config_entry.options
        self._chore_day = config.get(const.CONF_CHORE_DAY, None)
        self._period: int
        self._first_week: int
        config.get(const.CONF_FREQUENCY)
        self._period = helpers.to_period(config.get(const.CONF_PERIOD))
        self._first_week = config.get(const.CONF_FIRST_WEEK, 1)

    def _add_period_offset(self, start_date: date) -> date:
        return start_date + relativedelta(weeks=self._period)

    def _first_match(self, day: date) -> date:
        """Find the first chosen weekday from day on."""
        if self._chore_day is None:
            return day
        weekday = WEEKDAYS.index(self._chore_day)
        return day + relativedelta(days=(weekday - day.weekday()) % 7)

    def _find_candidate_date(self, day1: date) -> date | None:
        """Calculate possible date, for weekly frequency."""
        start_date = self._calculate_schedule_start_date()
        day1 = self.calculate_day1(day1, start_date)
        if self._chore_day is not None:
            day_index = WEEKDAYS.index(self._chore_day)
        else:  # if chore day is not set, just repeat the start date's day
            day_index = start_date.weekday()

        # Count weeks between Mondays: week numbers start again every year
        start_monday = start_date - timedelta(days=start_date.weekday())
        monday = day1 - timedelta(days=day1.weekday())
        weeks = (monday - start_monday).days // 7
        candidate = monday + timedelta(weeks=-weeks % self._period, days=day_index)
        if candidate < day1:
            candidate += timedelta(weeks=self._period)
        return candidate
