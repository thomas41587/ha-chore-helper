"""Tests for features that work together."""

from __future__ import annotations

from datetime import date

import pytest
from homeassistant.core import HomeAssistant, State
from pytest_homeassistant.common import mock_restore_cache

from custom_components.chore_helper.const import DOMAIN

ENTITY_ID = "sensor.test_chore"


async def call(hass: HomeAssistant, action: str, **data) -> None:
    """Call an action for the test chore."""
    await hass.services.async_call(
        DOMAIN, action, {"entity_id": ENTITY_ID, **data}, blocking=True
    )
    await hass.async_block_till_done()


def next_due(hass: HomeAssistant) -> str:
    """Return the next due date."""
    return str(hass.states.get(ENTITY_ID).attributes["next_due_date"])


async def test_remove_and_move_added_date(
    hass: HomeAssistant, freezer, setup_chore
) -> None:
    """Dates added by hand to a scheduled chore can be removed and moved."""
    freezer.move_to("2026-01-05 12:00:00+00:00")
    await setup_chore()  # every 7 days from 2026-01-05
    await call(hass, "complete")
    await call(hass, "add_date", date="2026-01-08")
    assert next_due(hass) == "2026-01-08"
    await call(hass, "offset_date", offset=1)
    assert next_due(hass) == "2026-01-09"
    await call(hass, "remove_date")
    assert next_due(hass) == "2026-01-12"
    # Both added and scheduled: gone after one call
    await call(hass, "add_date", date="2026-01-12")
    await call(hass, "remove_date", date="2026-01-12")
    assert next_due(hass) == "2026-01-19"


async def test_manual_chore_keeps_date_added_after_completion(
    hass: HomeAssistant, freezer, setup_chore
) -> None:
    """A restart does not finish a date added after the last completion."""
    freezer.move_to("2026-01-05 12:00:00+00:00")
    mock_restore_cache(
        hass,
        [
            State(
                ENTITY_ID,
                "0",
                {
                    "last_completed": "2026-01-05T10:00:00+00:00",
                    "add_dates": "2026-01-05",
                },
            )
        ],
    )
    await setup_chore(frequency="blank")
    assert next_due(hass) == "2026-01-05"


@pytest.mark.parametrize("frequency", ["every-n-days", "after-n-days", "blank"])
async def test_no_event_loop(
    hass: HomeAssistant, freezer, setup_chore, frequency
) -> None:
    """Actions called on chore_helper_loaded do not fire the event again."""
    freezer.move_to("2026-01-05 12:00:00+00:00")
    events = []

    async def handle(event) -> None:
        events.append(event)
        if len(events) < 10:
            await call(hass, "add_date", date=date(2026, 2, 1 + len(events)))
            await call(hass, "update_state")

    hass.bus.async_listen("chore_helper_loaded", handle)
    await setup_chore(frequency=frequency)
    await hass.async_block_till_done()
    before = len(events)
    await call(hass, "complete")
    assert len(events) - before <= 1
    assert len(events) <= 2
