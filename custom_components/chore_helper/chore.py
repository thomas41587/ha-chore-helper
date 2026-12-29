"""An entity for a single chore."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Any
from collections.abc import Generator
from dateutil.relativedelta import relativedelta
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    ATTR_DEVICE_CLASS,
    ATTR_UNIT_OF_MEASUREMENT,
    ATTR_HIDDEN,
    CONF_NAME,
)
from homeassistant.core import CALLBACK_TYPE, CoreState, callback
from homeassistant.helpers.event import async_track_point_in_time
from homeassistant.helpers.restore_state import RestoredExtraData, RestoreEntity

from . import calendar_sync, const, helpers
from .after_schedule import find_after_date
from .const import LOGGER
from .calendar import async_add_chore, async_remove_chore
from .due_time import due_datetime, has_passed
from .events import ChoreEvents


class Chore(RestoreEntity):
    """Chore Sensor class."""

    # Notes can be long and rarely change: keep them out of the recorder database.
    _unrecorded_attributes = frozenset({const.ATTR_NOTES})

    __slots__ = (
        "_attr_icon",
        "_attr_name",
        "_attr_state",
        "_due_dates",
        "_date_format",
        "_days",
        "_first_month",
        "_hidden",
        "_icon_normal",
        "_icon_today",
        "_icon_tomorrow",
        "_icon_overdue",
        "_last_month",
        "_last_updated",
        "_loaded_on",
        "_manual",
        "_next_due_date",
        "_forecast_dates",
        "_overdue",
        "_overdue_days",
        "_frequency",
        "_start_date",
        "_offset_dates",
        "_add_dates",
        "_remove_dates",
        "_unsub_due_time",
        "show_overdue_today",
        "config_entry",
        "last_completed",
        "last_completed_by",
        "_events",
    )

    def __init__(self, config_entry: ConfigEntry) -> None:
        """Read configuration and initialise class variables."""
        config = config_entry.options
        self.config_entry = config_entry
        self._events = ChoreEvents(self)
        self._attr_name = (
            config_entry.title
            if config_entry.title is not None
            else config.get(CONF_NAME)
        )
        self._hidden = config.get(ATTR_HIDDEN, False)
        self._manual = config.get(const.CONF_MANUAL)
        first_month = config.get(const.CONF_FIRST_MONTH, const.DEFAULT_FIRST_MONTH)
        months = [m["value"] for m in const.MONTH_OPTIONS]
        self._first_month: int = (
            months.index(first_month) + 1 if first_month in months else 1
        )
        last_month = config.get(const.CONF_LAST_MONTH, const.DEFAULT_LAST_MONTH)
        self._last_month: int = (
            months.index(last_month) + 1 if last_month in months else 12
        )
        self._icon_normal = config.get(const.CONF_ICON_NORMAL)
        self._icon_today = config.get(const.CONF_ICON_TODAY)
        self._icon_tomorrow = config.get(const.CONF_ICON_TOMORROW)
        self._icon_overdue = config.get(const.CONF_ICON_OVERDUE)
        self._date_format = config.get(
            const.CONF_DATE_FORMAT, const.DEFAULT_DATE_FORMAT
        )
        self._forecast_dates: int = config.get(const.CONF_FORECAST_DATES) or 0
        self.show_overdue_today: bool = (
            config.get(const.CONF_SHOW_OVERDUE_TODAY) or False
        )
        self._due_dates: list[date] = []
        self._next_due_date: date | None = None
        self._last_updated: datetime | None = None
        # Day of the last chore_helper_loaded event; polling skips until it changes
        self._loaded_on: date | None = None
        self.last_completed: datetime | None = None
        self.last_completed_by: str | None = None
        self._days: int | None = None
        self._overdue: bool = False
        self._overdue_days: int | None = None
        self._frequency: str = config.get(const.CONF_FREQUENCY)
        self._attr_state = self._days
        self._attr_icon = self._icon_normal
        self._start_date: date | None
        self._offset_dates: str = None
        self._add_dates: str = None
        self._remove_dates: str = None
        self._unsub_due_time: CALLBACK_TYPE | None = None
        try:
            self._start_date = helpers.to_date(config.get(const.CONF_START_DATE))
        except ValueError:
            self._start_date = None

    async def async_added_to_hass(self) -> None:
        """When sensor is added to HA, restore state and add it to calendar."""
        await super().async_added_to_hass()
        self.hass.data[const.DOMAIN][const.SENSOR_PLATFORM][self.entity_id] = self
        await self._events.async_restore()

        # Restore stored state
        if (state := await self.async_get_last_state()) is not None:
            self._last_updated = None
            self._attr_state = state.state
            self._days = state.attributes.get(const.ATTR_DAYS, None)
            next_due_date = (
                helpers.parse_datetime(state.attributes[const.ATTR_NEXT_DATE])
                if const.ATTR_NEXT_DATE in state.attributes
                else None
            )
            self._next_due_date = (
                None if next_due_date is None else next_due_date.date()
            )
            self.last_completed = (
                helpers.parse_datetime(state.attributes[const.ATTR_LAST_COMPLETED])
                if const.ATTR_LAST_COMPLETED in state.attributes
                else None
            )
            self.last_completed_by = state.attributes.get(const.ATTR_LAST_COMPLETED_BY)
            self._overdue = state.attributes.get(const.ATTR_OVERDUE, False)
            self._overdue_days = state.attributes.get(const.ATTR_OVERDUE_DAYS, None)
            # Older versions stored an empty string when no dates were left
            self._offset_dates = helpers.clean_dates(
                state.attributes.get(const.ATTR_OFFSET_DATES), offsets=True
            )
            self._add_dates = helpers.clean_dates(
                state.attributes.get(const.ATTR_ADD_DATES)
            )
            self._remove_dates = helpers.clean_dates(
                state.attributes.get(const.ATTR_REMOVE_DATES)
            )

        # Show current dates at once, also while Home Assistant is starting. The
        # first poll after the start fires the chore_helper_loaded event.
        await self._async_load_due_dates()
        if not self._manual:
            self.update_state()
        elif self.due_time is not None:
            # The due time may have passed or changed since the state was stored
            self._refresh_overdue()
            self._schedule_due_time()

        if self._manual and self._next_due_date is not None:
            calendar_sync.async_request_sync(self)

        # Create or add to calendar
        if not self.hidden:
            await async_add_chore(self.hass, self.entity_id)

    async def async_will_remove_from_hass(self) -> None:
        """When sensor is removed from HA, remove it and its calendar entity."""
        await super().async_will_remove_from_hass()
        self._cancel_due_time()
        calendar_sync.async_unload_chore(self.hass, self.config_entry.entry_id)
        self.hass.data[const.DOMAIN][const.SENSOR_PLATFORM].pop(self.entity_id, None)
        await async_remove_chore(self.hass, self.entity_id)

    @property
    def unique_id(self) -> str:
        """Return a unique ID to use for this sensor."""
        if "unique_id" in self.config_entry.data:  # From legacy config
            return self.config_entry.data["unique_id"]
        return self.config_entry.entry_id

    @property
    def name(self) -> str | None:
        """Return the name of the sensor."""
        return self._attr_name

    @property
    def next_due_date(self) -> date | None:
        """Return next date attribute."""
        return self._next_due_date

    @property
    def due_time(self) -> time | None:
        """Return the time of day the chore is due, or None for all day."""
        value = self.config_entry.options.get(const.CONF_DUE_TIME)
        return time.fromisoformat(value) if value else None

    @property
    def notes(self) -> str | None:
        """Return the notes, e.g. instructions, or None if there are none."""
        return (self.config_entry.options.get(const.CONF_NOTES) or "").strip() or None

    @property
    def owners(self) -> list[str]:
        """Return the person entity IDs of the owners."""
        return list(self.config_entry.options.get(const.CONF_OWNERS) or [])

    @property
    def next_due(self) -> datetime | None:
        """Return the local datetime the chore is due, or None without a due time."""
        if self._next_due_date is None or (due_time := self.due_time) is None:
            return None
        return due_datetime(self._next_due_date, due_time)

    @property
    def overdue(self) -> bool:
        """Return overdue attribute."""
        return self._overdue

    @property
    def overdue_days(self) -> int | None:
        """Return overdue_days attribute."""
        return self._overdue_days

    @property
    def upcoming(self) -> bool:
        """Return whether the chore is due within the configured number of days."""
        if self._next_due_date is None:
            return False
        upcoming_days = self.config_entry.options.get(const.CONF_UPCOMING_DAYS)
        if upcoming_days is None:
            return True
        # The number selector stores floats
        days = (self._next_due_date - helpers.now().date()).days
        return days <= int(upcoming_days)

    @property
    def offset_dates(self) -> str:
        """Return offset_dates attribute."""
        return self._offset_dates

    @property
    def add_dates(self) -> str:
        """Return add_dates attribute."""
        return self._add_dates

    @property
    def remove_dates(self) -> str:
        """Return remove_dates attribute."""
        return self._remove_dates

    @property
    def hidden(self) -> bool:
        """Return the hidden attribute."""
        return self._hidden

    @property
    def native_unit_of_measurement(self) -> str | None:
        """Return unit of measurement - None for numerical value."""
        return "day" if self._days == 1 else "days"

    @property
    def native_value(self) -> object:
        """Return the state of the sensor."""
        return self._attr_state

    @property
    def last_updated(self) -> datetime | None:
        """Return when the sensor was last updated."""
        return self._last_updated

    @property
    def icon(self) -> str:
        """Return the entity icon."""
        return self._attr_icon

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the state attributes."""
        return {
            const.ATTR_LAST_COMPLETED: self.last_completed,
            const.ATTR_LAST_COMPLETED_BY: self.last_completed_by,
            const.ATTR_OWNERS: self.owners,
            const.ATTR_LAST_UPDATED: self.last_updated,
            const.ATTR_OVERDUE: self.overdue,
            const.ATTR_OVERDUE_DAYS: self.overdue_days,
            const.ATTR_NEXT_DATE: self.next_due_date,
            const.ATTR_UPCOMING: self.upcoming,
            const.ATTR_DUE_TIME: self.due_time.isoformat() if self.due_time else None,
            const.ATTR_NEXT_DUE: self.next_due,
            const.ATTR_OFFSET_DATES: self.offset_dates,
            const.ATTR_ADD_DATES: self.add_dates,
            const.ATTR_REMOVE_DATES: self.remove_dates,
            const.ATTR_NOTES: self.notes,
            ATTR_UNIT_OF_MEASUREMENT: self.native_unit_of_measurement,
            # Needed for translations to work
            ATTR_DEVICE_CLASS: self.DEVICE_CLASS,
        }

    @property
    def extra_restore_state_data(self) -> RestoredExtraData:
        """Return the data to restore that is not in the state attributes."""
        return self._events.extra_data

    @property
    def DEVICE_CLASS(self) -> str:  # pylint: disable=C0103
        """Return the class of the sensor."""
        return const.DEVICE_CLASS

    def __repr__(self) -> str:
        """Return main sensor parameters."""
        return (
            f"{self.__class__.__name__}(name={self._attr_name}, "
            f"entity_id={self.entity_id}, "
            f"state={self.state}, "
            f"attributes={self.extra_state_attributes})"
        )

    def _find_candidate_date(self, day1: date) -> date | None:
        """Find the next possible date starting from day1.

        Only based on calendar, not looking at include/exclude days.
        Must be implemented for each child class.
        """
        raise NotImplementedError

    def _first_match(self, day: date) -> date:
        """Find the first date from day on that matches the chosen day, if any.

        Only used for "after" chores that were completed.
        """
        return day

    def _find_next_date(self, day1: date) -> date | None:
        """Find the next possible date for "every" and "after" chores."""
        if self._frequency[:6] != "after-" or self.last_completed is None:
            return self._find_candidate_date(day1)
        return find_after_date(
            day1,
            self._calculate_schedule_start_date(),
            self._first_match,
            self._add_period_offset,
            self.move_to_range,
        )

    async def _async_ready_for_update(self) -> bool:
        """Check if the schedule must be loaded by polling.

        That is once a day, and when a completion time set for later today has
        passed. Everything else refreshes the schedule itself.
        """
        now = helpers.now()
        if self._loaded_on != now.date():
            return True
        return (
            not self._manual
            and self._next_due_date == now.date()
            and self.last_completed is not None
            and self.last_completed.date() == now.date()
            and now.time() >= self.last_completed.time()
        )

    def date_inside(self, dat: date) -> bool:
        """Check if the date is inside first and last date."""
        month = dat.month
        if self._first_month <= self._last_month:
            return bool(self._first_month <= month <= self._last_month)
        return bool(self._first_month <= month or month <= self._last_month)

    def move_to_range(self, day: date) -> date:
        """If the date is not in range, move to the range."""
        if not self.date_inside(day):
            year = day.year
            month = day.month
            months = [m["label"] for m in const.MONTH_OPTIONS]
            if self._first_month <= self._last_month < month:
                LOGGER.debug(
                    "(%s) %s outside the range, looking from %s next year",
                    self._attr_name,
                    day,
                    months[self._first_month - 1],
                )
                return date(year + 1, self._first_month, 1)
            LOGGER.debug(
                "(%s) %s outside the range, searching from %s",
                self._attr_name,
                day,
                months[self._first_month - 1],
            )
            return date(year, self._first_month, 1)
        return day

    def chore_schedule(self) -> Generator[date]:
        """Get dates within configured date range."""
        start_date: date = self._calculate_start_date()
        for _ in range(int(self._forecast_dates) + 1):
            try:
                next_due_date = self._find_next_date(start_date)
            except (TypeError, ValueError):
                break
            if next_due_date is None:
                break
            if (new_date := self.move_to_range(next_due_date)) != next_due_date:
                start_date = new_date
            else:
                should_remove = False
                if self._remove_dates is not None:
                    for remove_date in self._remove_dates.split(" "):
                        if remove_date == (next_due_date.strftime("%Y-%m-%d")):
                            should_remove = True
                            break
                if not should_remove:
                    offset = None
                    if self._offset_dates is not None:
                        offset_compare = next_due_date.strftime("%Y-%m-%d")
                        for offset_date in self._offset_dates.split(" "):
                            if offset_date.startswith(offset_compare):
                                offset = int(offset_date.split(":")[1])
                                break
                    yield (
                        next_due_date
                        if offset is None
                        else next_due_date + relativedelta(days=offset)
                    )
                start_date = next_due_date + relativedelta(
                    days=1
                )  # look from the next day
        if self._add_dates:
            for add_date_str in self._add_dates.split(" "):
                yield datetime.strptime(add_date_str, "%Y-%m-%d").date()
        return

    async def _async_load_due_dates(self) -> None:
        """Fill the chore dates list."""
        self._due_dates.clear()
        for chore_date in self.chore_schedule():
            self._due_dates.append(chore_date)
        self._due_dates.sort()

    async def add_date(self, chore_date: date) -> None:
        """Add date to due dates."""
        add_dates = self._add_dates.split(" ") if self._add_dates else []
        date_str = chore_date.strftime("%Y-%m-%d")
        if date_str not in add_dates:
            add_dates.append(date_str)
            add_dates.sort()
            self._add_dates = " ".join(add_dates)
        else:
            LOGGER.warning(
                "%s was already added to %s",
                chore_date,
                self.name,
            )
        await self.async_refresh_schedule()

    def _replace_added_date(self, old: date, new: date | None) -> bool:
        """Remove or move a date that was added by hand, if it is one."""
        dates = set((self._add_dates or "").split())
        if old.isoformat() not in dates:
            return False
        dates.remove(old.isoformat())
        if new is not None:
            dates.add(new.isoformat())
        self._add_dates = " ".join(sorted(dates)) or None
        return True

    async def remove_date(self, chore_date: date | None = None) -> None:
        """Remove date from chore dates."""
        if chore_date is None:
            chore_date = self.next_due_date
        if chore_date is None:
            LOGGER.warning("No date to remove from %s", self.name)
            return
        if self._replace_added_date(chore_date, None):
            await self._async_load_due_dates()
            if chore_date not in self._due_dates:
                await self.async_refresh_schedule()
                return
        remove_dates = self._remove_dates.split(" ") if self._remove_dates else []
        date_str = chore_date.strftime("%Y-%m-%d")
        if date_str not in remove_dates:
            remove_dates.append(date_str)
            remove_dates.sort()
            self._remove_dates = " ".join(remove_dates)
        else:
            LOGGER.warning(
                "%s was already removed from %s",
                chore_date,
                self.name,
            )
        await self.async_refresh_schedule()

    async def offset_date(self, offset: int, chore_date: date | None = None) -> None:
        """Offset date in chore dates."""
        if chore_date is None:
            chore_date = self.next_due_date
        if chore_date is None:
            LOGGER.warning("No date to offset from %s", self.name)
            return
        if self._replace_added_date(chore_date, chore_date + timedelta(days=offset)):
            await self.async_refresh_schedule()
            return
        offset_dates = (
            [
                x
                for x in self._offset_dates.split(" ")
                if not x.startswith(chore_date.strftime("%Y-%m-%d"))
            ]
            if self._offset_dates
            else []
        )
        date_str = chore_date.strftime("%Y-%m-%d")
        offset_dates.append(f"{date_str}:{offset}")
        offset_dates.sort()
        self._offset_dates = " ".join(offset_dates)
        await self.async_refresh_schedule()

    async def clear_dates(self, types: list[str]) -> None:
        """Clear manually added, removed and/or moved dates."""
        if "add" in types:
            self._add_dates = None
        if "remove" in types:
            self._remove_dates = None
        if "offset" in types:
            self._offset_dates = None
        await self.async_refresh_schedule()

    def get_next_due_date(self, start_date: date, ignore_today=False) -> date | None:
        """Get next date from self._due_dates."""
        current_date_time = helpers.now()
        for d in self._due_dates:  # pylint: disable=invalid-name
            if d < start_date:
                continue
            if not ignore_today and d == current_date_time.date():
                expiration = time(23, 59, 59)

                if current_date_time.time() > expiration or (
                    self.last_completed is not None
                    and self.last_completed.date() == current_date_time.date()
                    and current_date_time.time() >= self.last_completed.time()
                ):
                    continue
            return d
        return None

    async def async_refresh_schedule(self) -> None:
        """Recompute the due dates and write the state at once.

        For actions, so this also updates chores with the manual_update option. It
        does not fire chore_helper_loaded: automations call actions on that event.
        """
        await self._async_load_due_dates()
        self.update_state()
        self.async_write_ha_state()

    async def async_device_update(self, warning: bool = True) -> None:
        """Update the chore and fire its events, also if nothing had to be updated."""
        await super().async_device_update(warning)
        self._events.async_check()

    async def async_update(self) -> None:
        """Load the schedule once a day, after Home Assistant has started."""
        if (
            self.hass.state is not CoreState.running
            or not await self._async_ready_for_update()
        ):
            return
        self._loaded_on = helpers.now().date()

        LOGGER.debug("(%s) Calling update", self._attr_name)
        await self._async_load_due_dates()
        LOGGER.debug(
            "(%s) Dates loaded, firing a chore_helper_loaded event",
            self._attr_name,
        )
        event_data = {
            "entity_id": self.entity_id,
            "due_dates": helpers.dates_to_texts(self._due_dates),
        }
        self.hass.bus.async_fire("chore_helper_loaded", event_data)
        if not self._manual:
            self.update_state()

    async def async_update_after_completion(self) -> None:
        """Recalculate the due dates and the state at once after a completion."""
        await self._async_load_due_dates()
        self.hass.bus.async_fire(
            "chore_helper_loaded",
            {
                "entity_id": self.entity_id,
                "due_dates": helpers.dates_to_texts(self._due_dates),
            },
        )
        self.update_state()
        self.async_write_ha_state()

    def _refresh_overdue(self) -> None:
        """Update overdue for the current due date, without looking for a new date."""
        if self._next_due_date is None:
            return
        next_due = self.next_due
        self._overdue = self._next_due_date < helpers.now().date() or (
            next_due is not None and has_passed(next_due)
        )
        if self._overdue:
            self._attr_icon = self._icon_overdue

    @callback
    def _cancel_due_time(self) -> None:
        """Cancel the timer for the due time."""
        if self._unsub_due_time is not None:
            self._unsub_due_time()
            self._unsub_due_time = None

    @callback
    def _schedule_due_time(self) -> None:
        """Set the timer that makes the chore overdue at its due time."""
        self._cancel_due_time()
        sensors = self.hass.data[const.DOMAIN][const.SENSOR_PLATFORM]
        if sensors.get(self.entity_id) is not self:
            return  # Not added yet, or already removed
        next_due = self.next_due
        if next_due is not None and not has_passed(next_due):
            self._unsub_due_time = async_track_point_in_time(
                self.hass, self._async_due_time_reached, next_due
            )

    @callback
    def _async_due_time_reached(self, _: datetime) -> None:
        """Make the chore overdue."""
        self._unsub_due_time = None
        self._refresh_overdue()
        self.async_write_ha_state()

    def update_state(self) -> None:
        """Pick the first event from chore dates, update attributes."""
        LOGGER.debug("(%s) Looking for next chore date", self._attr_name)
        self._last_updated = helpers.now()
        today = self._last_updated.date()
        self._next_due_date = self.get_next_due_date(self._calculate_start_date())
        if self._next_due_date is not None:
            LOGGER.debug(
                "(%s) next_due_date (%s), today (%s)",
                self._attr_name,
                self._next_due_date,
                today,
            )
            self._days = (self._next_due_date - today).days
            LOGGER.debug(
                "(%s) Found next chore date: %s, that is in %d days",
                self._attr_name,
                self._next_due_date,
                self._days,
            )
            self._attr_state = self._days
            if self._days > 1:
                self._attr_icon = self._icon_normal
            elif self._days < 0:
                self._attr_icon = self._icon_overdue
            elif self._days == 0:
                self._attr_icon = self._icon_today
            elif self._days == 1:
                self._attr_icon = self._icon_tomorrow
            self._overdue_days = 0 if self._days > -1 else abs(self._days)
            self._refresh_overdue()
        else:
            self._days = None
            self._attr_state = None
            self._attr_icon = self._icon_normal
            self._overdue = False
            self._overdue_days = None
        self._schedule_due_time()

        start_date = self._calculate_start_date()
        self._add_dates = helpers.clean_dates(self._add_dates, start_date)
        self._remove_dates = helpers.clean_dates(self._remove_dates, start_date)
        self._offset_dates = helpers.clean_dates(
            self._offset_dates, start_date, offsets=True
        )
        calendar_sync.async_request_sync(self)

    def calculate_day1(self, day1: date, schedule_start_date: date) -> date:
        """Calculate day1."""
        start_date = self._calculate_start_date()
        if start_date > day1:
            day1 = start_date
        if schedule_start_date > day1:
            day1 = schedule_start_date
        today = helpers.now().date()
        if (
            day1 == today
            and self.last_completed is not None
            and self.last_completed.date() == today
        ):
            day1 = day1 + relativedelta(days=1)
        return day1

    def _calculate_start_date(self) -> date:
        """Calculate start date based on the last completed date."""

        start_date = (
            self._start_date
            if self._start_date is not None
            else date(helpers.now().date().year - 1, 1, 1)
        )

        if self.last_completed is not None:
            last_completed = self.last_completed.date()

            if last_completed > start_date:
                start_date = last_completed
                # The day of completion is done, also when looking back at it later
                if self._frequency.startswith("every-"):
                    start_date += timedelta(days=1)
            elif last_completed == start_date:
                start_date += timedelta(days=1)

        return self.move_to_range(start_date)

    def _calculate_schedule_start_date(self) -> date:
        """Calculate start date for scheduling offsets."""

        after = self._frequency[:6] == "after-"
        start_date = self._start_date

        if after and self.last_completed is not None:
            earliest_date = self._add_period_offset(self.last_completed.date())

            if earliest_date > start_date:
                start_date = earliest_date

        return start_date

    def _add_period_offset(self, start_date: date) -> date:
        return start_date + timedelta(days=1)
