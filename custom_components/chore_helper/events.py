"""Events for automations that handle all chores."""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING, Any

from homeassistant.core import CoreState, callback
from homeassistant.helpers.restore_state import RestoredExtraData

from . import const, helpers

if TYPE_CHECKING:
    from .chore import Chore

EVENT_DUE = f"{const.DOMAIN}_due"
EVENT_OVERDUE = f"{const.DOMAIN}_overdue"
EVENT_COMPLETED = f"{const.DOMAIN}_completed"

# A chore can return to an earlier due date, so more than the last one is kept.
REMEMBERED_DATES = 20


class ChoreEvents:
    """Fire the due and overdue events of a chore once per due date."""

    def __init__(self, chore: Chore) -> None:
        """Start without any fired events."""
        self._chore = chore
        self._restored = False
        self._fired: dict[str, list[str]] = {EVENT_DUE: [], EVENT_OVERDUE: []}

    @property
    def extra_data(self) -> RestoredExtraData:
        """Return the due dates that already had their events, for storage."""
        return RestoredExtraData(
            {event: list(dates) for event, dates in self._fired.items()}
        )

    async def async_restore(self) -> None:
        """Restore which events were fired before a restart or options change."""
        self._restored = True
        if (stored := await self._chore.async_get_last_extra_data()) is None:
            return
        data = stored.as_dict()
        for event in self._fired:
            self._fired[event] = list(data.get(event, []))

    @callback
    def async_check(self) -> None:
        """Fire the events whose moment has come. Called on every poll."""
        chore = self._chore
        # The first update runs before the chore is added and its state restored.
        if not self._restored:
            return
        # Automations only listen once Home Assistant is fully started.
        if chore.hass.state is not CoreState.running or chore.next_due_date is None:
            return
        if self._is_due(chore.next_due_date):
            self._fire_once(EVENT_DUE, chore.next_due_date)
        # With a due time, chore.overdue is already set on the due date: that moment
        # has the due event, and this one follows on the next day.
        if chore.next_due_date < helpers.now().date():
            self._fire_once(EVENT_OVERDUE, chore.next_due_date)

    def _is_due(self, due_date: date) -> bool:
        """Return whether the due date, and the due time if set, was reached."""
        now = helpers.now()
        if due_date != now.date():
            return due_date < now.date()
        due_time = self._chore.due_time
        return due_time is None or now.time() >= due_time

    @callback
    def _fire_once(self, event: str, due_date: date) -> None:
        """Fire the event unless it was already fired for this due date."""
        fired = self._fired[event]
        if (text := due_date.isoformat()) in fired:
            return
        self._fired[event] = [*fired, text][-REMEMBERED_DATES:]
        self._chore.hass.bus.async_fire(event, event_data(self._chore))


def event_data(chore: Chore) -> dict[str, Any]:
    """Return the event data that all chore events share."""
    due_date, due_time = chore.next_due_date, chore.due_time
    data: dict[str, Any] = {
        "entity_id": chore.entity_id,
        "name": chore.name,
        const.ATTR_NEXT_DATE: due_date.isoformat() if due_date else None,
        const.ATTR_DUE_TIME: due_time.isoformat() if due_time else None,
        const.ATTR_OVERDUE_DAYS: chore.overdue_days or 0,
    }
    options = chore.config_entry.options
    for key in (const.CONF_NOTES, const.CONF_OWNERS):
        if value := options.get(key):
            data[key] = value
    return data


@callback
def async_fire_completed(chore: Chore) -> None:
    """Fire the completed event, after the next due date was calculated."""
    chore.hass.bus.async_fire(
        EVENT_COMPLETED,
        {
            **event_data(chore),
            const.ATTR_LAST_COMPLETED: chore.last_completed.isoformat(),
            const.ATTR_LAST_COMPLETED_BY: chore.last_completed_by,
        },
    )
