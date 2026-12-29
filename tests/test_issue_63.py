"""Tests for issue #63: failing updates, editing chores and diagnostics."""

from __future__ import annotations

import asyncio
from datetime import date
from http import HTTPStatus
from typing import Any

import pytest
from homeassistant.config_entries import ConfigEntryDisabler, ConfigEntryState
from homeassistant.core import HomeAssistant, State
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from pytest_homeassistant.common import MockConfigEntry, mock_restore_cache
from pytest_homeassistant.typing import ClientSessionGenerator

from custom_components.chore_helper import const
from custom_components.chore_helper.create import async_create_chore

ENTITY_ID = "sensor.test_chore"
DATE_ATTRIBUTES = ("add_dates", "remove_dates", "offset_dates")


async def _settle(hass: HomeAssistant) -> None:
    """Wait for pending work, but fail instead of hanging on a deadlock."""
    async with asyncio.timeout(10):
        await hass.async_block_till_done()


async def _update(hass: HomeAssistant) -> None:
    """Run the first update after the stored state was restored."""
    chore = hass.data[const.DOMAIN][const.SENSOR_PLATFORM][ENTITY_ID]
    await chore.async_update()
    chore.async_write_ha_state()


async def _edit(hass: HomeAssistant, entry: MockConfigEntry, **changes: Any) -> None:
    """Edit a chore through the real options flow."""
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "init"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "frequency": "every-n-days",
            "forecast_dates": 10,
            "hidden": changes.get("hidden", False),
        },
    )
    assert result["step_id"] == "detail"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {"period": changes.get("period", 7), "start_date": "2026-01-05"},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await _settle(hass)


def _assert_available(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """Check that the chore is loaded and its entity is provided."""
    assert entry.state is ConfigEntryState.LOADED
    state = hass.states.get(ENTITY_ID)
    assert state is not None
    assert state.state not in ("unavailable", "unknown")
    assert not state.attributes.get("restored")
    assert list(hass.data[const.DOMAIN][const.SENSOR_PLATFORM]) == [ENTITY_ID]


@pytest.mark.freeze_time("2026-01-06 12:00:00")
@pytest.mark.parametrize("stored", ["", " ", "not-a-date", "2026-01-13:"])
async def test_unusable_restored_dates(
    hass: HomeAssistant, setup_chore, stored: str
) -> None:
    """Unusable stored values do not break the update and become None."""
    attributes = dict.fromkeys(DATE_ATTRIBUTES, stored)
    if stored == "2026-01-13:":  # Only malformed as an offset
        attributes = {"offset_dates": stored}
    mock_restore_cache(hass, [State(ENTITY_ID, "6", attributes)])
    await setup_chore()
    await _update(hass)

    state = hass.states.get(ENTITY_ID)
    assert state.attributes["last_updated"] is not None
    assert state.state == "-1"  # Due on 2026-01-05
    for attribute in DATE_ATTRIBUTES:
        assert state.attributes[attribute] is None


@pytest.mark.freeze_time("2026-01-06 12:00:00")
async def test_valid_restored_dates_are_kept(hass: HomeAssistant, setup_chore) -> None:
    """Valid dates survive, also next to empty parts."""
    mock_restore_cache(
        hass,
        [
            State(
                ENTITY_ID,
                "2",
                {
                    "add_dates": " 2026-01-08  2026-01-20",
                    "remove_dates": "2026-01-12 ",
                    "offset_dates": "2026-01-19:-2",
                },
            )
        ],
    )
    await setup_chore()
    await _update(hass)

    state = hass.states.get(ENTITY_ID)
    assert state.attributes["last_updated"] is not None
    chore = hass.data[const.DOMAIN][const.SENSOR_PLATFORM][ENTITY_ID]
    due_dates = [chore.get_next_due_date(date(2026, 1, day)) for day in (6, 9, 18)]
    assert due_dates == [date(2026, 1, 8), date(2026, 1, 17), date(2026, 1, 20)]
    assert state.attributes["add_dates"] == "2026-01-08 2026-01-20"
    assert state.attributes["remove_dates"] == "2026-01-12"
    assert state.attributes["offset_dates"] == "2026-01-19:-2"


async def test_expired_dates_become_none(
    hass: HomeAssistant, setup_chore, freezer
) -> None:
    """When the last date expires, None is stored and later updates work."""
    freezer.move_to("2026-01-06 12:00:00")
    # Hidden, because a calendar event would leave a core timer behind
    await setup_chore(hidden=True)
    for service, data in (
        ("add_date", {"date": "2026-01-08"}),
        ("remove_date", {"date": "2026-01-12"}),
        ("offset_date", {"date": "2026-01-19", "offset": 1}),
    ):
        await hass.services.async_call(
            const.DOMAIN, service, {"entity_id": ENTITY_ID, **data}, blocking=True
        )
    chore = hass.data[const.DOMAIN][const.SENSOR_PLATFORM][ENTITY_ID]
    assert chore.add_dates == "2026-01-08"
    assert chore.remove_dates == "2026-01-12"
    assert chore.offset_dates == "2026-01-19:1"

    freezer.move_to("2026-01-21 12:00:00")
    await hass.services.async_call(
        const.DOMAIN, "complete", {"entity_id": ENTITY_ID}, blocking=True
    )
    assert (chore.add_dates, chore.remove_dates, chore.offset_dates) == (None,) * 3

    freezer.move_to("2026-01-22 12:00:00")
    await chore.async_update()
    assert chore.native_value == 4  # 2026-01-26


@pytest.mark.parametrize("hidden", [False, True])
async def test_edit_repeatedly(hass: HomeAssistant, setup_chore, hidden: bool) -> None:
    """The entity stays available after each of several edits."""
    entry = await setup_chore(hidden=hidden)
    unique_id = er.async_get(hass).async_get(ENTITY_ID).unique_id
    for period in (3, 4, 5, 6):
        await _edit(hass, entry, hidden=hidden, period=period)
        assert entry.options["period"] == period
        _assert_available(hass, entry)
        assert len(entry.update_listeners) == 1
    assert er.async_get(hass).async_get(ENTITY_ID).unique_id == unique_id


async def test_edit_toggles_hidden(hass: HomeAssistant, setup_chore) -> None:
    """Showing a hidden chore creates the calendar without a deadlock."""
    entry = await setup_chore(hidden=True)
    assert hass.states.get("calendar.chores") is None
    for hidden in (False, True, False):
        await _edit(hass, entry, hidden=hidden)
        _assert_available(hass, entry)
        calendar = hass.data[const.DOMAIN][const.CALENDAR_PLATFORM]
        assert calendar.entities == ([] if hidden else [ENTITY_ID])
    assert hass.states.get("calendar.chores").state != "unavailable"


async def test_edit_without_calendar(
    hass: HomeAssistant, setup_chore, caplog: pytest.LogCaptureFixture
) -> None:
    """Upstream #67: no KeyError 'calendar' when editing a hidden chore."""
    entry = await setup_chore(hidden=True)
    assert const.CALENDAR_PLATFORM not in hass.data[const.DOMAIN]
    await _edit(hass, entry, hidden=True, period=3)
    _assert_available(hass, entry)
    assert "KeyError" not in caplog.text
    assert "Error while removing entity" not in caplog.text


async def test_edit_keeps_last_completed(hass: HomeAssistant, setup_chore) -> None:
    """Reloading after an edit restores the state of the chore."""
    entry = await setup_chore()
    await hass.services.async_call(
        const.DOMAIN, "complete", {"entity_id": ENTITY_ID}, blocking=True
    )
    chores = hass.data[const.DOMAIN][const.SENSOR_PLATFORM]
    last_completed = chores[ENTITY_ID].last_completed
    chores[ENTITY_ID].async_write_ha_state()
    await _edit(hass, entry, period=3)
    assert chores[ENTITY_ID].last_completed == last_completed


async def test_rename_entry(hass: HomeAssistant, setup_chore) -> None:
    """Renaming the config entry still renames the entity."""
    entry = await setup_chore()
    hass.config_entries.async_update_entry(entry, title="Renamed")
    await _settle(hass)
    _assert_available(hass, entry)
    assert hass.states.get(ENTITY_ID).name == "Renamed"


@pytest.mark.parametrize("hidden", [False, True])
async def test_reload_disable_enable_remove(
    hass: HomeAssistant,
    setup_chore,
    hidden: bool,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The config entry can be reloaded, disabled, enabled and removed."""
    entry = await setup_chore(hidden=hidden)
    manager = hass.config_entries
    for _ in range(3):
        assert await manager.async_reload(entry.entry_id)
        await _settle(hass)
        _assert_available(hass, entry)

    assert await manager.async_set_disabled_by(entry.entry_id, ConfigEntryDisabler.USER)
    await _settle(hass)
    assert entry.state is ConfigEntryState.NOT_LOADED
    assert hass.data[const.DOMAIN][const.SENSOR_PLATFORM] == {}

    assert await manager.async_set_disabled_by(entry.entry_id, None)
    await _settle(hass)
    _assert_available(hass, entry)

    result = await manager.async_remove(entry.entry_id)
    await _settle(hass)
    assert result == {"require_restart": False}
    assert hass.states.get(ENTITY_ID) is None
    assert er.async_get(hass).async_get(ENTITY_ID) is None
    assert hass.data[const.DOMAIN][const.SENSOR_PLATFORM] == {}
    assert not [
        r
        for r in caplog.records
        if r.levelname in ("ERROR", "WARNING")
        and r.name != "asyncio"  # Reports slow steps on a busy machine
        and "chore_helper" in r.getMessage()
        and "not been tested" not in r.getMessage()
    ]


async def test_unload_first_of_two_chores(hass: HomeAssistant, setup_chore) -> None:
    """Unloading the chore that created the calendar leaves the other one working."""
    first = await setup_chore("First")
    second = await setup_chore()
    manager = hass.config_entries

    assert await manager.async_reload(first.entry_id)
    await _settle(hass)
    assert hass.states.get("sensor.first").state != "unavailable"
    await manager.async_set_disabled_by(first.entry_id, ConfigEntryDisabler.USER)
    await _settle(hass)
    await _edit(hass, second, period=3)
    _assert_available(hass, second)
    await manager.async_remove(first.entry_id)
    await _settle(hass)
    await _edit(hass, second, period=4)
    _assert_available(hass, second)


async def test_diagnostics(
    hass: HomeAssistant, hass_client: ClientSessionGenerator
) -> None:
    """Diagnostics can be downloaded for loaded and disabled UI chores."""
    assert await async_setup_component(hass, "diagnostics", {})
    assert await async_setup_component(hass, const.DOMAIN, {})
    options = {"frequency": "every-n-days", "period": 3, "start_date": "2026-01-05"}
    await async_create_chore(hass, {"name": "Other", **options})
    entry = await async_create_chore(hass, {"name": "Test chore", **options})
    await _settle(hass)
    assert "unique_id" not in entry.data
    client = await hass_client()
    url = f"/api/diagnostics/config_entry/{entry.entry_id}"

    response = await client.get(url)
    assert response.status == HTTPStatus.OK
    data = (await response.json())["data"]
    assert data["entity_id"] == ENTITY_ID
    assert data["attributes"]["next_due_date"] is not None
    assert data["config_entry"]["entry_id"] == entry.entry_id

    await hass.config_entries.async_set_disabled_by(
        entry.entry_id, ConfigEntryDisabler.USER
    )
    response = await client.get(url)
    assert response.status == HTTPStatus.OK
    data = (await response.json())["data"]
    assert data["entity_id"] is None
    assert data["config_entry"]["entry_id"] == entry.entry_id
