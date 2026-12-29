"""Tests for issue #39: next due dates update slowly."""

from __future__ import annotations

from datetime import timedelta
from unittest.mock import patch

import homeassistant.util.dt as dt_util
import pytest
from homeassistant.const import EVENT_HOMEASSISTANT_STARTED
from homeassistant.core import CoreState, HomeAssistant, State
from pytest_homeassistant.common import (
    async_capture_events,
    async_fire_time_changed,
    mock_restore_cache,
)

from custom_components.chore_helper.chore import Chore

ENTITY_ID = "sensor.test_chore"
# Tests that poll use hidden chores: the calendar entity keeps a timer running.
# Chores start on 2026-01-05 and repeat every 7 days: 5, 12, 19, 26 January.
NOW = "2026-01-06 20:00:00+00:00"


def _next(hass: HomeAssistant) -> str:
    """Return the next due date as text."""
    return str(hass.states.get(ENTITY_ID).attributes["next_due_date"])


async def _call(hass: HomeAssistant, action: str, **data) -> None:
    """Call an action for the test chore, without waiting for polling."""
    await hass.services.async_call(
        "chore_helper", action, {"entity_id": ENTITY_ID, **data}, blocking=True
    )


async def _poll(hass: HomeAssistant, freezer, seconds: int = 11) -> None:
    """Move the time forward and let Home Assistant poll."""
    freezer.tick(timedelta(seconds=seconds))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)


def _completed(day: str) -> State:
    """Return a stored state of a chore that was completed on a day."""
    return State(
        ENTITY_ID,
        "0",
        {"last_completed": f"{day}T10:00:00+00:00", "next_due_date": day},
    )


@pytest.mark.freeze_time(NOW)
async def test_restored_chore_is_current_at_once(
    hass: HomeAssistant, setup_chore
) -> None:
    """A chore with a stored state (restart, changed options) is not stale."""
    mock_restore_cache(hass, [_completed("2026-01-05")])
    await setup_chore()
    assert _next(hass) == "2026-01-12"


@pytest.mark.freeze_time(NOW)
async def test_date_during_startup(hass: HomeAssistant, setup_chore, freezer) -> None:
    """Dates are there during startup; the loaded event waits for the start."""
    events = async_capture_events(hass, "chore_helper_loaded")
    hass.set_state(CoreState.not_running)
    await setup_chore(hidden=True)
    assert _next(hass) == "2026-01-05"
    await _poll(hass, freezer)
    assert not events

    hass.set_state(CoreState.running)
    hass.bus.async_fire(EVENT_HOMEASSISTANT_STARTED)
    await _poll(hass, freezer)
    assert [event.data["entity_id"] for event in events] == [ENTITY_ID]


@pytest.mark.freeze_time(NOW)
async def test_date_actions_are_immediate(hass: HomeAssistant, setup_chore) -> None:
    """Every date action shows its result without polling."""
    mock_restore_cache(hass, [_completed("2026-01-05")])
    await setup_chore()

    await _call(hass, "add_date", date="2026-01-08")
    assert _next(hass) == "2026-01-08"
    assert hass.states.get(ENTITY_ID).state == "2"


@pytest.mark.freeze_time(NOW)
async def test_remove_and_offset_are_immediate(
    hass: HomeAssistant, setup_chore
) -> None:
    """Removing and moving a date recompute the schedule."""
    mock_restore_cache(hass, [_completed("2026-01-05")])
    await setup_chore()

    await _call(hass, "offset_date", date="2026-01-12", offset=2)
    assert _next(hass) == "2026-01-14"
    await _call(hass, "remove_date", date="2026-01-12")
    assert _next(hass) == "2026-01-19"


@pytest.mark.freeze_time(NOW)
async def test_update_state_recomputes(hass: HomeAssistant, setup_chore) -> None:
    """The update_state action does not work on old due dates."""
    await setup_chore()
    chore = hass.data["chore_helper"]["sensor"][ENTITY_ID]
    chore.last_completed = dt_util.now() - timedelta(days=1)
    chore._due_dates = []
    await _call(hass, "update_state")
    assert _next(hass) == "2026-01-12"


@pytest.mark.freeze_time(NOW)
async def test_expired_dates_do_not_block_updates(
    hass: HomeAssistant, setup_chore
) -> None:
    """Updates keep working after all added, removed and moved dates expired."""
    stored = _completed("2026-01-05")
    empty = {"add_dates": "", "remove_dates": "", "offset_dates": ""}
    mock_restore_cache(hass, [State(ENTITY_ID, "0", {**stored.attributes, **empty})])
    await setup_chore()
    assert _next(hass) == "2026-01-12"
    await _call(hass, "update_state")
    assert _next(hass) == "2026-01-12"


async def test_local_midnight(hass: HomeAssistant, setup_chore, freezer) -> None:
    """The days change at local midnight, not at UTC midnight."""
    await hass.config.async_set_time_zone("Europe/Berlin")
    freezer.move_to("2026-01-06 22:59:55+00:00")  # 23:59:55 in Berlin
    mock_restore_cache(hass, [_completed("2026-01-05")])
    await setup_chore(hidden=True)
    assert hass.states.get(ENTITY_ID).state == "6"

    await _poll(hass, freezer)
    assert hass.states.get(ENTITY_ID).state == "5"


@pytest.mark.freeze_time(NOW)
async def test_manual_update(hass: HomeAssistant, setup_chore, freezer) -> None:
    """A chore with manual_update only changes through its actions."""
    events = async_capture_events(hass, "chore_helper_loaded")
    await setup_chore(hidden=True, manual_update=True)
    assert _next(hass) == "None"
    await _poll(hass, freezer)
    await _poll(hass, freezer)
    assert len(events) == 1
    assert _next(hass) == "None"

    await _call(hass, "update_state")
    assert _next(hass) == "2026-01-05"
    assert hass.states.get(ENTITY_ID).state == "-1"

    await _poll(hass, freezer, seconds=24 * 3600)
    assert len(events) == 2
    assert hass.states.get(ENTITY_ID).state == "-1"
    await _call(hass, "update_state")
    assert hass.states.get(ENTITY_ID).state == "-2"


@pytest.mark.freeze_time(NOW)
@pytest.mark.parametrize("manual", [False, True])
async def test_polling_is_cheap(
    hass: HomeAssistant, setup_chore, freezer, manual: bool
) -> None:
    """The schedule is computed once a day, not on every poll."""
    await setup_chore(hidden=True, manual_update=manual)
    await _poll(hass, freezer)
    with patch.object(
        Chore, "chore_schedule", autospec=True, side_effect=Chore.chore_schedule
    ) as schedule:
        for _ in range(5):
            await _poll(hass, freezer)
        assert schedule.call_count == 0


@pytest.mark.freeze_time(NOW)
async def test_custom_chore(hass: HomeAssistant, setup_chore, freezer) -> None:
    """An added date of a custom chore shows at once and counts down."""
    events = async_capture_events(hass, "chore_helper_loaded")
    await setup_chore(hidden=True, frequency="blank")
    await _poll(hass, freezer)
    await _poll(hass, freezer)
    assert len(events) == 1

    await _call(hass, "add_date", date="2026-01-08")
    assert hass.states.get(ENTITY_ID).state == "2"
    await _poll(hass, freezer, seconds=24 * 3600)
    assert hass.states.get(ENTITY_ID).state == "1"


@pytest.mark.freeze_time(NOW)
async def test_completed_later_today(hass: HomeAssistant, setup_chore, freezer) -> None:
    """A completion time later today is picked up once that time has passed."""
    await setup_chore(hidden=True, start_date="2026-01-06")
    await _poll(hass, freezer)
    chore = hass.data["chore_helper"]["sensor"][ENTITY_ID]
    chore.last_completed = dt_util.now() + timedelta(minutes=5)
    assert not await chore._async_ready_for_update()
    freezer.tick(timedelta(minutes=6))
    assert await chore._async_ready_for_update()


@pytest.mark.freeze_time(NOW)
async def test_actions_do_not_fire_loaded(hass: HomeAssistant, setup_chore) -> None:
    """Automations on the loaded event may call actions without a loop."""
    await setup_chore()
    events = async_capture_events(hass, "chore_helper_loaded")
    await _call(hass, "add_date", date="2026-01-08")
    await _call(hass, "update_state")
    await hass.async_block_till_done()
    assert not events
