"""Entity for a monthly chore."""

from __future__ import annotations

from calendar import monthrange
from datetime import date, timedelta
from math import gcd

from dateutil.relativedelta import relativedelta
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import WEEKDAYS

from . import const, helpers
from .chore import Chore

# Limit for the search, for each calendar month that can be due. A due date can lie just
# outside its month and so be in range only in some years: weekdays repeat after 28
# years, or 40 around a year like 2100.
MAX_YEARS = 40


class MonthlyChore(Chore):
    """Chore every nth weekday of each month."""

    __slots__ = (
        "_day_of_month",
        "_chore_day",
        "_monthly_force_week_numbers",
        "_period",
        "_weekday_order_number",
        "_week_order_number",
        "_due_date_offset",
    )

    def __init__(self, config_entry: ConfigEntry) -> None:
        """Read parameters specific for Monthly Chore Frequency."""
        super().__init__(config_entry)
        config = config_entry.options
        day_of_month = config.get(const.CONF_DAY_OF_MONTH)
        self._day_of_month: int | None = (
            int(day_of_month) if day_of_month is not None and day_of_month > 0 else None
        )
        self._chore_day = config.get(const.CONF_CHORE_DAY, None)
        self._monthly_force_week_numbers = config.get(
            const.CONF_FORCE_WEEK_NUMBERS, False
        )
        self._due_date_offset = int(config.get(const.CONF_DUE_DATE_OFFSET) or 0)
        self._weekday_order_number: int | None
        self._week_order_number: int | None
        order_number = int(config.get(const.CONF_WEEKDAY_ORDER_NUMBER) or 1)
        if self._monthly_force_week_numbers:
            self._weekday_order_number = None
            self._week_order_number = order_number
        else:
            self._weekday_order_number = order_number
            self._week_order_number = None
        self._period = helpers.to_period(config.get(const.CONF_PERIOD))

    @staticmethod
    def viable_weeks_in_month(
        date_of_month: date,
        chore_day: int,
        last_week_must_contain_chore_day: bool = False,
    ) -> int:
        """Find the highest week number that contains the chore day in the month."""
        first_of_month = date(date_of_month.year, date_of_month.month, 1)
        last_of_month = first_of_month + relativedelta(day=31)
        first_monday = first_of_month - timedelta(days=first_of_month.weekday())
        if last_week_must_contain_chore_day:
            last_chore_day_offset = (last_of_month.weekday() - chore_day) % 7
            last_chore_day = last_of_month - timedelta(days=last_chore_day_offset)
        else:
            last_chore_day = last_of_month
        # Not from week numbers, they start again in December or January
        return (last_chore_day - first_monday).days // 7 + 1

    @staticmethod
    def nth_week_date(week_number: int, date_of_month: date, chore_day: int) -> date:
        """Find weekday in the nth week of the month."""
        first_of_month = date(date_of_month.year, date_of_month.month, 1)
        actual_week_number = (
            week_number
            if week_number > 0
            else max(
                MonthlyChore.viable_weeks_in_month(date_of_month, chore_day, False)
                + week_number
                + 1,
                1,
            )
        )

        return first_of_month + relativedelta(
            days=chore_day - first_of_month.weekday() + (actual_week_number - 1) * 7
        )

    @staticmethod
    def nth_weekday_date(
        weekday_number: int, date_of_month: date, chore_day: int
    ) -> date:
        """Find nth weekday of the month."""
        first_of_month = date(date_of_month.year, date_of_month.month, 1)
        actual_weekday_number = (
            weekday_number
            if weekday_number > 0
            else max(
                MonthlyChore.viable_weeks_in_month(date_of_month, chore_day, True)
                + weekday_number
                + 1,
                1,
            )
        )

        # 1st of the month is before the day of chore
        # (so 1st chore week the week when month starts)
        if chore_day >= first_of_month.weekday() or weekday_number < 0:
            return first_of_month + relativedelta(
                days=chore_day
                - first_of_month.weekday()
                + (actual_weekday_number - 1) * 7
            )
        return first_of_month + relativedelta(
            days=7
            - first_of_month.weekday()
            + chore_day
            + (actual_weekday_number - 1) * 7
        )

    def _due_date(self, month_index: int, start_date: date) -> date:
        """Return the due date for a month, counted in months since year 0.

        The date can be just outside the month, e.g. in the 1st week of the month.
        """
        first_of_month = date(month_index // 12, month_index % 12 + 1, 1)
        if self._chore_day is None:
            last_day = monthrange(first_of_month.year, first_of_month.month)[1]
            due_date = first_of_month.replace(
                day=min(self._day_of_month or start_date.day, last_day)
            )
        elif self._week_order_number is not None:
            due_date = MonthlyChore.nth_week_date(
                self._week_order_number,
                first_of_month,
                WEEKDAYS.index(self._chore_day),
            )
        else:
            due_date = MonthlyChore.nth_weekday_date(
                self._weekday_order_number,
                first_of_month,
                WEEKDAYS.index(self._chore_day),
            )
        if self._period == 1:  # The offset is only used for longer periods
            return due_date
        return due_date + timedelta(days=self._due_date_offset)

    def _find_due_month(
        self, day1: date, first_month: int, period: int, start_date: date
    ) -> int | None:
        """Find the first month with a due date in range, starting from day1.

        Only looks at every n-th month (n = period), counted from first_month.
        """
        month_index = _month_index(day1)
        month_index += (first_month - month_index) % period
        # A due date is in its month or in the one before or after it
        possible = {
            month
            for month in range(12)
            if any(
                self.date_inside(date(2000, (month + shift) % 12 + 1, 1))
                for shift in (-1, 0, 1)
            )
        }
        repeats_after = 12 // gcd(12, period)
        if not any(
            (month_index + n * period) % 12 in possible for n in range(repeats_after)
        ):
            return None
        for _ in range(repeats_after * MAX_YEARS):
            if month_index // 12 >= date.max.year:
                break
            if month_index % 12 in possible:
                due_date = self._due_date(month_index, start_date)
                if due_date >= day1 and self.date_inside(due_date):
                    return month_index
            month_index += period
        return None

    def _add_period_offset(self, start_date: date) -> date:
        """Add the period, used for "after" chores.

        With a chosen day, start looking half a month earlier. That finds the due date
        closest to the full period, so completing a chore a few days late does not
        skip a month.
        """
        earliest = start_date + relativedelta(months=self._period)
        if self._chore_day is not None or self._day_of_month is not None:
            return earliest - timedelta(days=14)
        # The offset is only used for longer periods
        return earliest + timedelta(
            days=0 if self._period == 1 else self._due_date_offset
        )

    def _first_match(self, day: date) -> date:
        """Find the first chosen day of a month from day on."""
        if self._chore_day is None and self._day_of_month is None:
            return day
        # The chosen day of the previous month can be in this month
        month_index = _month_index(day) - 1
        while (match := self._due_date(month_index, day)) < day:
            month_index += 1
        return match

    def _completed_early(self, day1: date, start_date: date) -> bool:
        """Check if the chore was already completed for the month of day1.

        A completion counts for the closest due date. A chore due on the 31st and
        completed on the 1st was completed late, not early for the new month.
        """
        if self.last_completed is None:
            return False
        completed = self.last_completed.date()
        month_index = _month_index(day1)
        if _month_index(completed) != month_index:
            return False
        due_date = self._due_date(month_index, start_date)
        previous = self._due_date(month_index - self._period, start_date)
        return due_date - completed <= completed - previous

    def _find_candidate_date(self, day1: date) -> date | None:
        schedule_start_date = self._calculate_schedule_start_date()
        day1 = self.calculate_day1(day1, schedule_start_date)
        if self._completed_early(day1, schedule_start_date):
            day1 = day1 + relativedelta(months=1, day=1)

        first_month = _month_index(schedule_start_date)
        # The first due date in range, whatever the period
        first_due_month = self._find_due_month(
            schedule_start_date, first_month, 1, schedule_start_date
        )
        if first_due_month is None:
            return None
        month_index = self._find_due_month(
            day1, first_month, self._period, schedule_start_date
        )
        if month_index is None:
            # None of the due months is in range: count from the range instead
            month_index = self._find_due_month(
                day1, first_due_month, self._period, schedule_start_date
            )
        if month_index is None:
            return None
        return self._due_date(month_index, schedule_start_date)


def _month_index(day: date) -> int:
    """Return the number of months since year 0."""
    return day.year * 12 + day.month - 1
