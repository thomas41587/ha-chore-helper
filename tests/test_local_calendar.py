"""Write due dates to the real Local Calendar integration (#57)."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from custom_components.chore_helper.const import DOMAIN

pytest.importorskip("ical")

FAMILY = "calendar.family"

pytestmark = pytest.mark.freeze_time("2026-01-05 18:00:00")


@pytest.fixture
def expected_lingering_timers() -> bool:
    """Allow the alarms that core sets for calendar events."""
    return True


@pytest.fixture
async def family(hass: HomeAssistant, tmp_path: Path) -> None:
    """Set up an empty Local Calendar that is stored in a temporary folder."""
    hass.config.config_dir = str(tmp_path)
    (tmp_path / ".storage").mkdir()
    entry = MockConfigEntry(
        domain="local_calendar",
        title="Family",
        data={"calendar_name": "Family", "storage_key": "family"},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(FAMILY) is not None


async def _wait(hass: HomeAssistant, freezer) -> None:
    freezer.tick(timedelta(seconds=6))
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done(wait_background_tasks=True)


async def _events(hass: HomeAssistant) -> list[dict[str, Any]]:
    result = await hass.services.async_call(
        "calendar",
        "get_events",
        {
            "entity_id": FAMILY,
            "start_date_time": "2026-01-01 00:00:00",
            "end_date_time": "2026-03-01 00:00:00",
        },
        blocking=True,
        return_response=True,
    )
    return result[FAMILY]["events"]


@pytest.mark.parametrize(
    ("options", "first", "second"),
    [
        ({}, "2026-01-05", "2026-01-12"),
        (
            {"due_time": "18:30:00"},
            "2026-01-05T18:30:00-08:00",
            "2026-01-12T18:30:00-08:00",
        ),
    ],
    ids=["all day", "due time"],
)
async def test_event_follows_due_date(
    hass: HomeAssistant, freezer, family, setup_chore, options, first, second
) -> None:
    """The event is created, replaced on completion and deleted with the chore."""
    entry = await setup_chore(target_calendar=FAMILY, notes="Blue cloth", **options)
    await _wait(hass, freezer)
    (event,) = await _events(hass)
    assert event["start"] == first
    assert event["summary"] == "Test chore"
    assert event["description"] == "Blue cloth"

    await hass.services.async_call(
        DOMAIN, "complete", {"entity_id": "sensor.test_chore"}, blocking=True
    )
    await _wait(hass, freezer)
    assert [event["start"] for event in await _events(hass)] == [second]

    await hass.config_entries.async_remove(entry.entry_id)
    await _wait(hass, freezer)
    assert await _events(hass) == []
