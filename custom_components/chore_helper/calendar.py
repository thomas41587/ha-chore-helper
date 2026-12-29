"""Chore Helper calendar.

All visible chores share one calendar. It belongs to no config entry, because it
has to outlive each single chore: EntitiesCalendarData adds it with the first
visible chore and removes it with the last one.
"""

from __future__ import annotations
import asyncio
import contextlib

from datetime import datetime, time, timedelta

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import Event, HomeAssistant
from homeassistant.helpers.entity_platform import EntityPlatform
from homeassistant.setup import async_setup_component

from .const import CALENDAR_NAME, CALENDAR_PLATFORM, DOMAIN, LOGGER, SENSOR_PLATFORM
from .due_time import event_period

SCAN_INTERVAL = timedelta(minutes=1)


async def async_add_chore(hass: HomeAssistant, entity_id: str) -> None:
    """Show a chore in the shared calendar."""
    data = hass.data[DOMAIN].setdefault(CALENDAR_PLATFORM, EntitiesCalendarData(hass))
    data.add_entity(entity_id)
    await data.async_sync_calendar()


async def async_remove_chore(hass: HomeAssistant, entity_id: str) -> None:
    """Take a chore out of the shared calendar."""
    if (data := hass.data[DOMAIN].get(CALENDAR_PLATFORM)) is not None:
        data.remove_entity(entity_id)
        await data.async_sync_calendar()


class ChoreCalendar(CalendarEntity):
    """The chore helper calendar class."""

    def __init__(self) -> None:
        """Create empty calendar."""
        self._cal_data: dict = {}
        self._attr_name = CALENDAR_NAME

    @property
    def event(self) -> CalendarEvent | None:
        """Return the next upcoming event."""
        return self.hass.data[DOMAIN][CALENDAR_PLATFORM].event

    @property
    def name(self) -> str | None:
        """Return the name of the entity."""
        return self._attr_name

    async def async_update(self) -> None:
        """Update all calendars."""
        await self.hass.data[DOMAIN][CALENDAR_PLATFORM].async_update()

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        """Get all events in a specific time frame."""
        return await self.hass.data[DOMAIN][CALENDAR_PLATFORM].async_get_events(
            hass, start_date, end_date
        )

    @property
    def extra_state_attributes(self) -> dict | None:
        """Return the device state attributes."""
        if self.hass.data[DOMAIN][CALENDAR_PLATFORM].event is None:
            # No tasks, we don't need to show anything.
            return None
        return {}


class EntitiesCalendarData:
    """Class used by the Entities Calendar class to hold all entity events."""

    __slots__ = "_hass", "event", "entities", "_lock", "_platform"

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize an Entities Calendar Data."""
        self._hass = hass
        self.event: CalendarEvent | None = None
        self.entities: list[str] = []
        self._lock = asyncio.Lock()
        self._platform: EntityPlatform | None = None

    async def async_sync_calendar(self) -> None:
        """Add, refresh or remove the calendar to match the listed chores."""
        async with self._lock:  # Chores load and unload concurrently
            if not self.entities:
                if self._platform is not None:
                    await self._platform.async_reset()
                self.event = None
                return
            if self._platform is None:
                if not await async_setup_component(self._hass, CALENDAR_PLATFORM, {}):
                    LOGGER.error("Cannot create the chore calendar")
                    return
                self._platform = self._create_platform()
            if self._platform.entities:
                for calendar in list(self._platform.entities.values()):
                    await calendar.async_update_ha_state(True)
            else:
                LOGGER.debug("Creating chore calendar")
                await self._platform.async_add_entities([ChoreCalendar()], True)

    def _create_platform(self) -> EntityPlatform:
        """Create an entity platform without a config entry."""
        platform = EntityPlatform(
            hass=self._hass,
            logger=LOGGER,
            domain=CALENDAR_PLATFORM,
            platform_name=DOMAIN,
            platform=None,
            scan_interval=SCAN_INTERVAL,
            entity_namespace=None,
        )
        platform.async_prepare()

        async def shutdown(_: Event) -> None:
            """Stop the timers, but keep the last state."""
            platform.async_shutdown()
            for calendar in list(platform.entities.values()):
                # Cancels the timers for the start and end of the next event
                await calendar.async_will_remove_from_hass()

        self._hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, shutdown)
        return platform

    def add_entity(self, entity_id: str) -> None:
        """Append entity ID to the calendar."""
        if entity_id not in self.entities:
            self.entities.append(entity_id)

    def remove_entity(self, entity_id: str) -> None:
        """Remove entity ID from the calendar."""
        with contextlib.suppress(ValueError):
            self.entities.remove(entity_id)

    async def async_get_events(
        self, hass: HomeAssistant, start_datetime: datetime, end_datetime: datetime
    ) -> list[CalendarEvent]:
        """Get all tasks in a specific time frame."""
        events: list[CalendarEvent] = []
        if SENSOR_PLATFORM not in hass.data[DOMAIN]:
            return events
        start_date = start_datetime.date()
        end_date = end_datetime.date()
        for entity in self.entities:
            if (
                entity not in hass.data[DOMAIN][SENSOR_PLATFORM]
                or hass.data[DOMAIN][SENSOR_PLATFORM][entity].hidden
            ):
                continue
            chore = hass.data[DOMAIN][SENSOR_PLATFORM][entity]
            start = chore.get_next_due_date(start_date, True)
            today = datetime.now().date()
            while start is not None and start_date <= start <= end_date:
                if chore.show_overdue_today and (start < today):
                    start = today

                event_start, event_end = event_period(start, chore.due_time)
                name = chore.name if chore.name is not None else "Unknown"
                event = CalendarEvent(
                    summary=name,
                    start=event_start,
                    end=event_end,
                    description=chore.notes,
                )
                # The dates match, but a timed event can be outside the time frame
                if event.all_day or (
                    event_start < end_datetime and event_end > start_datetime
                ):
                    events.append(event)
                start = chore.get_next_due_date(start + timedelta(days=1), True)
        return events

    async def async_update(self) -> None:
        """Get the latest data."""
        chores = self._hass.data[DOMAIN][SENSOR_PLATFORM]
        next_due_dates = {}
        for entity in self.entities:
            chore = chores.get(entity)
            if chore is not None and chore.next_due_date is not None:
                next_due_dates[entity] = chore.next_due_date
        if not next_due_dates:
            self.event = None
            return
        entity_id = min(
            next_due_dates,
            key=lambda k: (next_due_dates[k], chores[k].due_time or time.min),
        )
        chore = chores[entity_id]
        start, end = event_period(next_due_dates[entity_id], chore.due_time)
        self.event = CalendarEvent(
            summary=chore.name,
            start=start,
            end=end,
            description=chore.notes,
        )
