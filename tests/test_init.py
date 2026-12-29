"""Basic tests for setting up a chore."""

from __future__ import annotations

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component

from custom_components.chore_helper.create import async_create_chore


@pytest.mark.freeze_time("2026-01-06 12:00:00")
async def test_setup_and_complete(hass: HomeAssistant, setup_chore) -> None:
    """A chore loads with a due date and can be completed."""
    await setup_chore()
    state = hass.states.get("sensor.test_chore")
    assert state is not None
    assert state.attributes["next_due_date"] is not None

    await hass.services.async_call(
        "chore_helper", "complete", {"entity_id": "sensor.test_chore"}, blocking=True
    )
    await hass.async_block_till_done()
    assert hass.states.get("calendar.chores") is not None


async def test_create_without_ui(hass: HomeAssistant) -> None:
    """The shared helper creates a loaded chore."""
    assert await async_setup_component(hass, "chore_helper", {})
    entry = await async_create_chore(
        hass,
        {
            "name": "Sweep",
            "frequency": "every-n-days",
            "period": 3,
            "start_date": "2026-01-05",
            "forecast_dates": 5,
        },
    )
    await hass.async_block_till_done()
    assert entry.title == "Sweep"
    assert entry.options["period"] == 3
    assert hass.states.get("sensor.sweep") is not None
