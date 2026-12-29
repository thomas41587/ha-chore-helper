"""Tests for the due, overdue and completed events (#82)."""

from __future__ import annotations

import shutil
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from homeassistant.components import automation
from homeassistant.components.automation.config import AUTOMATION_BLUEPRINT_SCHEMA
from homeassistant.components.blueprint.models import Blueprint
from homeassistant.core import CoreState, Event, HomeAssistant
from homeassistant.helpers import restore_state
from homeassistant.setup import async_setup_component
from homeassistant.util import yaml as yaml_util
from pytest_homeassistant.common import (
    MockConfigEntry,
    async_capture_events,
    async_fire_time_changed,
    async_mock_load_restore_state_from_storage,
    async_mock_service,
)

ENTITY_ID = "sensor.test_chore"
BLUEPRINT = (
    Path(__file__).parent.parent
    / "blueprints/automation/chore_helper/chore_notification.yaml"
)

type Events = dict[str, list[Event]]


@pytest.fixture(autouse=True)
async def utc(hass: HomeAssistant) -> None:
    """Use UTC, so that frozen times are local times."""
    await hass.config.async_set_time_zone("UTC")


@pytest.fixture
def expected_lingering_timers() -> bool:
    """Allow the timer that Home Assistant's calendar entity keeps at shutdown."""
    return True


@pytest.fixture
def events(hass: HomeAssistant) -> Events:
    """Capture the chore events."""
    return {
        kind: async_capture_events(hass, f"chore_helper_{kind}")
        for kind in ("due", "overdue", "completed")
    }


def dates(events: Events, kind: str) -> list[str]:
    """Return the due dates of the captured events."""
    return [event.data["next_due_date"] for event in events[kind]]


async def poll(hass: HomeAssistant, freezer: Any, when: str) -> None:
    """Move the clock and let Home Assistant poll the chores."""
    freezer.move_to(when)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


async def call(hass: HomeAssistant, action: str, **data: Any) -> None:
    """Call an action of the integration for the test chore."""
    await hass.services.async_call(
        "chore_helper", action, {"entity_id": ENTITY_ID, **data}, blocking=True
    )
    await hass.async_block_till_done()


async def restart(
    hass: HomeAssistant, freezer: Any, entry: MockConfigEntry, when: str
) -> None:
    """Restart the chore with the state read back from storage."""
    await restore_state.async_get(hass).async_dump_states()
    await hass.config_entries.async_forward_entry_unload(entry, "sensor")
    await async_mock_load_restore_state_from_storage(hass)
    freezer.move_to(when)
    hass.set_state(CoreState.starting)
    await hass.config_entries.async_forward_entry_setups(entry, ["sensor"])
    await hass.async_block_till_done()


@pytest.mark.freeze_time("2026-01-11 12:00:00")
async def test_due_and_overdue_once(
    hass: HomeAssistant, freezer, setup_chore, events: Events
) -> None:
    """Every due date gives one due and one overdue event."""
    await setup_chore()
    await call(hass, "complete", last_completed="2026-01-05 10:00:00")
    await poll(hass, freezer, "2026-01-11 23:59:50")
    assert not events["due"]

    await poll(hass, freezer, "2026-01-12 00:00:05")
    assert [event.data for event in events["due"]] == [
        {
            "entity_id": ENTITY_ID,
            "name": "Test chore",
            "next_due_date": "2026-01-12",
            "due_time": None,
            "overdue_days": 0,
        }
    ]
    await call(hass, "update_state")
    await poll(hass, freezer, "2026-01-12 15:00:00")
    assert not events["overdue"]

    await poll(hass, freezer, "2026-01-13 00:00:05")
    await call(hass, "update_state")
    await poll(hass, freezer, "2026-01-14 08:00:00")
    assert dates(events, "due") == ["2026-01-12"]
    assert dates(events, "overdue") == ["2026-01-12"]
    assert events["overdue"][0].data["overdue_days"] == 1

    await call(hass, "complete")
    await poll(hass, freezer, "2026-01-19 00:00:05")
    assert dates(events, "due") == ["2026-01-12", "2026-01-19"]
    assert dates(events, "overdue") == ["2026-01-12"]


@pytest.mark.freeze_time("2026-01-12 07:00:00")
async def test_due_time(
    hass: HomeAssistant, freezer, setup_chore, events: Events
) -> None:
    """With a due time, the chore becomes due at that time."""
    await setup_chore(due_time="18:00:00", start_date="2026-01-12")
    await poll(hass, freezer, "2026-01-12 17:59:55")
    assert not events["due"]
    await poll(hass, freezer, "2026-01-12 18:00:05")
    await poll(hass, freezer, "2026-01-12 18:00:15")
    assert dates(events, "due") == ["2026-01-12"]
    assert events["due"][0].data["due_time"] == "18:00:00"
    # The attribute is set at once, the overdue event follows on the next day
    assert hass.states.get(ENTITY_ID).attributes["overdue"] is True
    assert not events["overdue"]
    await poll(hass, freezer, "2026-01-13 00:00:05")
    assert dates(events, "overdue") == ["2026-01-12"]


@pytest.mark.freeze_time("2026-01-12 07:00:00")
async def test_completed(
    hass: HomeAssistant, freezer, setup_chore, events: Events
) -> None:
    """Completing fires an event with the new due date and the set options."""
    await setup_chore(
        due_time="18:00:00",
        start_date="2026-01-12",
        notes="Use the blue bucket",
        owners=["person.anna"],
    )
    await call(hass, "complete")
    assert [event.data for event in events["completed"]] == [
        {
            "entity_id": ENTITY_ID,
            "name": "Test chore",
            "next_due_date": "2026-01-19",
            "due_time": "18:00:00",
            "overdue_days": 0,
            "notes": "Use the blue bucket",
            "owners": ["person.anna"],
            "last_completed": "2026-01-12T07:00:00+00:00",
            "last_completed_by": None,
        }
    ]
    await poll(hass, freezer, "2026-01-12 18:00:05")
    assert not events["due"]


@pytest.mark.freeze_time("2026-01-12 07:00:00")
async def test_restart_does_not_repeat(
    hass: HomeAssistant, hass_storage, freezer, setup_chore, events: Events
) -> None:
    """Events that already fired are remembered across a restart."""
    entry = await setup_chore(start_date="2026-01-12")
    await poll(hass, freezer, "2026-01-12 07:00:10")
    assert dates(events, "due") == ["2026-01-12"]

    await restart(hass, freezer, entry, "2026-01-12 09:00:00")
    hass.set_state(CoreState.running)
    await poll(hass, freezer, "2026-01-12 09:00:10")
    assert dates(events, "due") == ["2026-01-12"]

    await poll(hass, freezer, "2026-01-13 00:00:05")
    await restart(hass, freezer, entry, "2026-01-13 09:00:00")
    hass.set_state(CoreState.running)
    await poll(hass, freezer, "2026-01-13 09:00:10")
    assert dates(events, "due") == ["2026-01-12"]
    assert dates(events, "overdue") == ["2026-01-12"]


@pytest.mark.freeze_time("2026-01-10 07:00:00")
async def test_missed_while_off(
    hass: HomeAssistant, hass_storage, freezer, setup_chore, events: Events
) -> None:
    """Events missed while Home Assistant was off fire once it has started."""
    entry = await setup_chore(start_date="2026-01-12")
    await restart(hass, freezer, entry, "2026-01-14 09:00:00")
    # Automations do not listen yet
    await poll(hass, freezer, "2026-01-14 09:00:10")
    assert not events["due"]

    hass.set_state(CoreState.running)
    await poll(hass, freezer, "2026-01-14 09:00:20")
    await poll(hass, freezer, "2026-01-14 09:00:30")
    assert dates(events, "due") == ["2026-01-12"]
    assert dates(events, "overdue") == ["2026-01-12"]
    assert events["overdue"][0].data["overdue_days"] == 2


@pytest.mark.freeze_time("2026-01-13 07:00:00")
async def test_options_change_does_not_repeat(
    hass: HomeAssistant, freezer, setup_chore, events: Events
) -> None:
    """Changing the options reloads the chore, but does not repeat events."""
    entry = await setup_chore(start_date="2026-01-12")
    await poll(hass, freezer, "2026-01-13 07:00:10")
    hass.config_entries.async_update_entry(
        entry, options={**entry.options, "notes": "New"}
    )
    await hass.async_block_till_done()
    await poll(hass, freezer, "2026-01-13 07:00:20")
    assert dates(events, "due") == ["2026-01-12"]
    assert dates(events, "overdue") == ["2026-01-12"]


@pytest.mark.freeze_time("2026-01-12 07:00:00")
async def test_moved_due_date(
    hass: HomeAssistant, freezer, setup_chore, events: Events
) -> None:
    """A moved due date fires again, moving it back does not."""
    await setup_chore(start_date="2026-01-12")
    await poll(hass, freezer, "2026-01-12 07:00:10")
    await call(hass, "offset_date", date="2026-01-12", offset=1)
    await poll(hass, freezer, "2026-01-13 00:00:05")
    assert dates(events, "due") == ["2026-01-12", "2026-01-13"]
    await call(hass, "offset_date", date="2026-01-12", offset=0)
    await poll(hass, freezer, "2026-01-13 00:00:15")
    assert dates(events, "due") == ["2026-01-12", "2026-01-13"]


@pytest.mark.freeze_time("2026-01-12 07:00:00")
@pytest.mark.parametrize(
    "options",
    [{"frequency": "blank"}, {"manual_update": True}],
    ids=["blank", "manual"],
)
async def test_manual_chore(
    hass: HomeAssistant, freezer, setup_chore, events: Events, options: dict[str, Any]
) -> None:
    """A chore that is only updated by hand fires its events as well."""
    await setup_chore(start_date="2026-01-12", **options)
    await poll(hass, freezer, "2026-01-12 07:00:10")
    assert not events["due"]
    if options.get("frequency") == "blank":
        await call(hass, "add_date", date=date(2026, 1, 12))
    await call(hass, "update_state")
    await call(hass, "update_state")
    await poll(hass, freezer, "2026-01-12 07:00:20")
    await poll(hass, freezer, "2026-01-12 07:00:30")
    assert dates(events, "due") == ["2026-01-12"]
    assert not events["overdue"]


def test_blueprint_schema() -> None:
    """The blueprint is valid for Home Assistant."""
    blueprint = Blueprint(
        yaml_util.load_yaml_dict(str(BLUEPRINT)),
        expected_domain="automation",
        path="chore_helper/chore_notification.yaml",
        schema=AUTOMATION_BLUEPRINT_SCHEMA,
    )
    assert blueprint.validate() is None
    assert set(blueprint.inputs) == {"events", "chores", "notification"}


@pytest.mark.freeze_time("2026-01-12 07:00:00")
@pytest.mark.parametrize(
    ("inputs", "expected"),
    [
        ({}, ["Sweep is due today.", "Test chore is due today."]),
        ({"chores": [ENTITY_ID]}, ["Test chore is due today."]),
        ({"events": ["chore_helper_completed"]}, ["Test chore was completed."]),
    ],
)
async def test_blueprint_automation(
    hass: HomeAssistant,
    freezer,
    setup_chore,
    tmp_path: Path,
    inputs: dict[str, Any],
    expected: list[str],
) -> None:
    """One automation from the blueprint handles all chores."""
    hass.config.config_dir = str(tmp_path)
    target = tmp_path / "blueprints/automation/chore_helper"
    target.mkdir(parents=True)
    shutil.copy(BLUEPRINT, target)
    calls = async_mock_service(hass, "notify", "phone")
    assert await async_setup_component(
        hass,
        automation.DOMAIN,
        {
            automation.DOMAIN: {
                "alias": "Chores",
                "use_blueprint": {
                    "path": "chore_helper/chore_notification.yaml",
                    "input": {
                        "notification": [
                            {
                                "action": "notify.phone",
                                "data": {
                                    "title": "{{ title }}",
                                    "message": "{{ message }}",
                                },
                            }
                        ],
                        **inputs,
                    },
                },
            }
        },
    )
    await hass.async_block_till_done()
    assert hass.states.get("automation.chores").state == "on"

    await setup_chore(start_date="2026-01-12")
    await setup_chore("Sweep", start_date="2026-01-12")
    await poll(hass, freezer, "2026-01-12 07:00:10")
    await call(hass, "complete")
    assert sorted(item.data["message"] for item in calls) == expected
