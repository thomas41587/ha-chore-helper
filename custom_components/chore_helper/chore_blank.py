"""Entity for a manually-scheduled chore."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from homeassistant.config_entries import ConfigEntry

from . import helpers
from .chore import Chore
from .const import LOGGER


class BlankChore(Chore):
    """Chore without a schedule: only due on the dates added by an action.

    The add_dates attribute is the complete list of open dates. Removing, moving
    and completing change that list, so remove_dates and offset_dates are not used.
    """

    __slots__ = ("_handled_completion", "_restored")

    def __init__(self, config_entry: ConfigEntry) -> None:
        """Initialise the chore."""
        super().__init__(config_entry)
        self._handled_completion: datetime | None = None
        self._restored = False

    async def async_added_to_hass(self) -> None:
        """Restore the state, in which the last completion is already handled."""
        await super().async_added_to_hass()
        self._handled_completion = self.last_completed
        self._restored = True

    def _find_candidate_date(self, day1: date) -> date | None:
        """Do not return any date for blank frequency."""
        return None

    def _calculate_start_date(self) -> date:
        """Do not limit the added dates."""
        return date.min

    async def _async_ready_for_update(self) -> bool:
        """Update once a day; the actions update the state themselves."""
        return self._loaded_on != helpers.now().date()

    def _open_dates(self) -> list[date]:
        """Return the added dates."""
        return sorted(date.fromisoformat(x) for x in (self._add_dates or "").split())

    def _set_open_dates(self, dates: set[date]) -> None:
        """Replace the added dates."""
        self._add_dates = " ".join(helpers.dates_to_texts(sorted(dates))) or None

    async def _async_load_due_dates(self) -> None:
        """Use the added dates as due dates."""
        self._due_dates = self._open_dates()

    def get_next_due_date(self, start_date: date, ignore_today=False) -> date | None:
        """Get the next open date.

        Completed dates are no longer in the list, so a date added for today
        counts even if the chore was already completed today.
        """
        return next((day for day in self._due_dates if day >= start_date), None)

    async def remove_date(self, chore_date: date | None = None) -> None:
        """Remove an added date, by default the next one."""
        dates = set(self._open_dates())
        chore_date = chore_date or min(dates, default=None)
        if chore_date in dates:
            self._set_open_dates(dates - {chore_date})
        else:
            LOGGER.warning("%s is not a date of %s", chore_date, self.name)
        await self.async_refresh_schedule()

    async def offset_date(self, offset: int, chore_date: date | None = None) -> None:
        """Move an added date, by default the next one."""
        dates = set(self._open_dates())
        chore_date = chore_date or min(dates, default=None)
        if chore_date in dates:
            moved = chore_date + timedelta(days=offset)
            self._set_open_dates(dates - {chore_date} | {moved})
        else:
            LOGGER.warning("%s is not a date of %s", chore_date, self.name)
        await self.async_refresh_schedule()

    async def async_update_after_completion(self) -> None:
        """Update the state only, there is no schedule to recalculate."""
        await self.async_refresh_schedule()

    def update_state(self) -> None:
        """Finish completed dates, then update the state from the open dates."""
        dates = self._open_dates()
        if self._restored and self.last_completed != self._handled_completion:
            self._handled_completion = self.last_completed
            if self.last_completed is not None:
                completed = self.last_completed.date()
                dates = [day for day in dates if day > completed]
        self._set_open_dates(set(dates))
        self._remove_dates = self._remove_dates or None
        self._offset_dates = self._offset_dates or None
        self._due_dates = dates
        super().update_state()
