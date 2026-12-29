"""Tests for issue #83: life cycle of the shared calendar, and clear_dates."""

from __future__ import annotations

import asyncio
from datetime import timedelta

import pytest
import voluptuous as vol
from homeassistant.config_entries import ConfigEntryDisabler, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from custom_components import chore_helper
from custom_components.chore_helper import const, helpers

CALENDAR = "calendar.chores"
CHORE = "sensor.test_chore"

pytestmark = pytest.mark.freeze_time("2026-01-06 12:00:00")


async def _unload(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """Unload the sensor of a chore, as reloading and disabling do."""
    assert await hass.config_entries.async_forward_entry_unload(entry, "sensor")
    await hass.async_block_till_done()


async def _load(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """Load the sensor of a chore again."""
    await chore_helper.async_setup_entry(hass, entry)
    await hass.async_block_till_done()


async def _summaries(hass: HomeAssistant) -> set[str]:
    """Return the names of the chores the calendar lists for January."""
    response = await hass.services.async_call(
        "calendar",
        "get_events",
        {
            "entity_id": CALENDAR,
            "start_date_time": "2026-01-06 00:00:00",
            "end_date_time": "2026-01-31 00:00:00",
        },
        blocking=True,
        return_response=True,
    )
    return {event["summary"] for event in response[CALENDAR]["events"]}


def _assert_no_calendar(hass: HomeAssistant) -> None:
    """Check that nothing is left of the calendar."""
    assert hass.states.async_entity_ids("calendar") == []
    registry = er.async_get(hass)
    assert not [e for e in registry.entities.values() if e.domain == "calendar"]


async def test_removed_with_last_chore(
    hass: HomeAssistant, setup_chore, caplog: pytest.LogCaptureFixture
) -> None:
    """The calendar goes with the last chore and returns with a new one."""
    first = await setup_chore("First")
    second = await setup_chore("Second")
    assert hass.states.async_entity_ids("calendar") == [CALENDAR]

    await hass.config_entries.async_remove(first.entry_id)
    await hass.async_block_till_done()
    assert hass.states.async_entity_ids("calendar") == [CALENDAR]
    assert await _summaries(hass) == {"Second"}
    assert hass.states.get(CALENDAR).attributes["message"] == "Second"

    await hass.config_entries.async_remove(second.entry_id)
    await hass.async_block_till_done()
    _assert_no_calendar(hass)

    await setup_chore("Third")
    assert hass.states.async_entity_ids("calendar") == [CALENDAR]
    assert await _summaries(hass) == {"Third"}
    assert "ERROR" not in caplog.text


async def test_survives_reload_of_first_chore(
    hass: HomeAssistant, setup_chore, caplog: pytest.LogCaptureFixture
) -> None:
    """Reloading the chore that was set up first keeps the calendar."""
    first = await setup_chore("First")
    await setup_chore("Second")

    await _unload(hass, first)
    assert await _summaries(hass) == {"Second"}
    await _load(hass, first)
    assert hass.states.async_entity_ids("calendar") == [CALENDAR]
    assert await _summaries(hass) == {"First", "Second"}
    assert "ERROR" not in caplog.text


async def test_reload_of_only_chore(hass: HomeAssistant, setup_chore) -> None:
    """Reloading the only chore brings the calendar back under the same ID."""
    entry = await setup_chore()
    await _unload(hass, entry)
    _assert_no_calendar(hass)
    await _load(hass, entry)
    assert hass.states.async_entity_ids("calendar") == [CALENDAR]


@pytest.mark.skipif(
    not hasattr(chore_helper, "async_unload_entry"),
    reason="needs async_unload_entry from issue #63",
)
async def test_disable_first_chore(hass: HomeAssistant, setup_chore) -> None:
    """Disabling chores through the config entry works like removing them."""
    first = await setup_chore("First")
    second = await setup_chore("Second")
    for entry in (first, second):
        assert hass.states.async_entity_ids("calendar") == [CALENDAR]
        await hass.config_entries.async_set_disabled_by(
            entry.entry_id, ConfigEntryDisabler.USER
        )
        await hass.async_block_till_done()
        assert entry.state is ConfigEntryState.NOT_LOADED
    _assert_no_calendar(hass)


async def test_hiding_chores(
    hass: HomeAssistant, setup_chore, caplog: pytest.LogCaptureFixture
) -> None:
    """Hiding a chore takes it out; hiding the last one removes the calendar."""
    first = await setup_chore("First")
    second = await setup_chore("Second")

    for entry, left in ((first, {"Second"}), (second, set())):
        hass.config_entries.async_update_entry(
            entry, options={**entry.options, "hidden": True}
        )
        await hass.async_block_till_done()
        if left:
            assert await _summaries(hass) == left
    _assert_no_calendar(hass)
    assert hass.states.get("sensor.first") is not None

    hass.config_entries.async_update_entry(
        first, options={**first.options, "hidden": False}
    )
    await hass.async_block_till_done()
    assert await _summaries(hass) == {"First"}
    assert "ERROR" not in caplog.text


async def test_only_hidden_chores(
    hass: HomeAssistant, setup_chore, caplog: pytest.LogCaptureFixture
) -> None:
    """A hidden chore does not create a calendar and can be removed."""
    entry = await setup_chore(hidden=True)
    _assert_no_calendar(hass)
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    _assert_no_calendar(hass)
    assert "ERROR" not in caplog.text


async def test_concurrent_changes(
    hass: HomeAssistant, setup_chore, caplog: pytest.LogCaptureFixture
) -> None:
    """Chores that load and unload at the same time share one calendar."""
    entries = [await setup_chore(name) for name in ("First", "Second", "Third")]
    await asyncio.gather(*(_unload(hass, entry) for entry in entries))
    _assert_no_calendar(hass)
    await asyncio.gather(*(_load(hass, entry) for entry in entries))
    assert hass.states.async_entity_ids("calendar") == [CALENDAR]
    await asyncio.gather(
        _unload(hass, entries[0]), _unload(hass, entries[1]), _unload(hass, entries[2])
    )
    _assert_no_calendar(hass)
    assert "ERROR" not in caplog.text


async def test_renamed_chore_stays_in_calendar(
    hass: HomeAssistant, setup_chore
) -> None:
    """Changing the entity ID of a chore keeps it in the calendar."""
    await setup_chore()
    er.async_get(hass).async_update_entity(CHORE, new_entity_id="sensor.renamed")
    await hass.async_block_till_done()
    assert await _summaries(hass) == {"Test chore"}


async def test_event_cleared_without_due_dates(
    hass: HomeAssistant, setup_chore, freezer
) -> None:
    """The next event disappears when no due date remains."""
    await setup_chore()
    assert hass.states.get(CALENDAR).attributes["message"] == "Test chore"

    chore = hass.data[const.DOMAIN][const.SENSOR_PLATFORM][CHORE]
    chore._loaded_on = helpers.now().date()  # Do not load the dates again
    chore._due_dates.clear()
    chore.update_state()
    freezer.tick(timedelta(seconds=61))
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get(CALENDAR).state == "off"
    assert "message" not in hass.states.get(CALENDAR).attributes


async def test_update_with_missing_chore(hass: HomeAssistant, setup_chore) -> None:
    """A listed chore whose entity is gone is skipped."""
    await setup_chore()
    data = hass.data[const.DOMAIN][const.CALENDAR_PLATFORM]
    data.entities.append("sensor.gone")
    await data.async_update()
    assert data.event.summary == "Test chore"


async def _change_dates(hass: HomeAssistant) -> None:
    """Add, remove and move a date."""
    for service, data in (
        ("add_date", {"date": "2026-01-08"}),
        ("remove_date", {"date": "2026-01-12"}),
        ("offset_date", {"date": "2026-01-19", "offset": 1}),
    ):
        await hass.services.async_call(
            const.DOMAIN, service, {"entity_id": CHORE, **data}, blocking=True
        )


@pytest.mark.parametrize(
    ("data", "cleared"),
    [
        ({}, {"add_dates", "remove_dates", "offset_dates"}),
        ({"type": "remove"}, {"remove_dates"}),
        ({"type": ["add", "offset"]}, {"add_dates", "offset_dates"}),
    ],
)
async def test_clear_dates(
    hass: HomeAssistant, setup_chore, data: dict, cleared: set[str]
) -> None:
    """The action clears the chosen kinds of dates right away."""
    await setup_chore()
    await _change_dates(hass)
    await hass.services.async_call(
        const.DOMAIN, "clear_dates", {"entity_id": CHORE, **data}, blocking=True
    )
    attributes = hass.states.get(CHORE).attributes
    expected = {
        "add_dates": "2026-01-08",
        "remove_dates": "2026-01-12",
        "offset_dates": "2026-01-19:1",
    }
    for attribute, value in expected.items():
        assert attributes[attribute] == (None if attribute in cleared else value)


async def test_clear_dates_recalculates(hass: HomeAssistant, setup_chore) -> None:
    """A removed due date is due again after clearing."""
    await setup_chore(start_date="2026-01-12")
    chore = hass.data[const.DOMAIN][const.SENSOR_PLATFORM][CHORE]
    await chore.remove_date()
    await chore._async_load_due_dates()
    chore.update_state()
    assert str(chore.next_due_date) == "2026-01-19"

    await hass.services.async_call(
        const.DOMAIN, "clear_dates", {"entity_id": CHORE}, blocking=True
    )
    state = hass.states.get(CHORE)
    assert str(state.attributes["next_due_date"]) == "2026-01-12"
    assert state.state == "6"


async def test_clear_dates_bad_input(
    hass: HomeAssistant, setup_chore, caplog: pytest.LogCaptureFixture
) -> None:
    """Unknown types are rejected; an unknown chore does not stop the others."""
    await setup_chore()
    await _change_dates(hass)
    with pytest.raises(vol.Invalid):
        await hass.services.async_call(
            const.DOMAIN,
            "clear_dates",
            {"entity_id": CHORE, "type": "other"},
            blocking=True,
        )
    await hass.services.async_call(
        const.DOMAIN,
        "clear_dates",
        {"entity_id": ["sensor.gone", CHORE]},
        blocking=True,
    )
    assert "sensor.gone" in caplog.text
    assert hass.states.get(CHORE).attributes["remove_dates"] is None
