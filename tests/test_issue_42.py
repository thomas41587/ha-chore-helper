"""Tests for assigning owners to chores (#42)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
import voluptuous as vol
import yaml
from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import Context, HomeAssistant, State
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.entity_component import async_update_entity
from homeassistant.helpers.template import Template
from homeassistant.setup import async_setup_component
from pytest_homeassistant.common import (
    async_fire_time_changed,
    async_mock_service,
    mock_restore_cache,
)

from custom_components.chore_helper import const

DOCS = Path(__file__).parent.parent / "docs" / "changes" / "issue-42.md"
needs_docs = pytest.mark.skipif(not DOCS.exists(), reason="Docs were merged")
CHORE = "sensor.test_chore"
ANNA = "person.anna"
BEN = "person.ben"

pytestmark = pytest.mark.freeze_time("2026-01-06 12:00:00")


async def _complete(
    hass: HomeAssistant, context: Context | None = None, **data: Any
) -> Any:
    """Complete the chore and return who completed it."""
    await hass.services.async_call(
        const.DOMAIN,
        "complete",
        {"entity_id": CHORE, **data},
        blocking=True,
        context=context,
    )
    await async_update_entity(hass, CHORE)
    return hass.states.get(CHORE).attributes[const.ATTR_LAST_COMPLETED_BY]


async def test_attributes_without_owners(hass: HomeAssistant, setup_chore) -> None:
    """An existing chore has no owners and was completed by nobody."""
    await setup_chore()
    attributes = hass.states.get(CHORE).attributes
    assert attributes[const.ATTR_OWNERS] == []
    assert attributes[const.ATTR_LAST_COMPLETED_BY] is None


async def test_config_flow_owners(hass: HomeAssistant) -> None:
    """Owners can be chosen when a chore is created."""
    result = await hass.config_entries.flow.async_init(
        const.DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            "name": "Test chore",
            const.CONF_FREQUENCY: "blank",
            const.CONF_OWNERS: [ANNA, BEN],
        },
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert hass.states.get(CHORE).attributes[const.ATTR_OWNERS] == [ANNA, BEN]


@pytest.mark.parametrize("cleared", [{}, {const.CONF_OWNERS: []}])
async def test_options_flow_clears_owners(
    hass: HomeAssistant, setup_chore, cleared: dict[str, Any]
) -> None:
    """Owners can be cleared in the options."""
    entry = await setup_chore(**{const.CONF_FREQUENCY: "blank", "owners": [ANNA]})
    assert hass.states.get(CHORE).attributes[const.ATTR_OWNERS] == [ANNA]

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {const.CONF_FREQUENCY: "blank", **cleared}
    )
    result = await hass.config_entries.options.async_configure(result["flow_id"], {})
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert hass.states.get(CHORE).attributes[const.ATTR_OWNERS] == []


async def test_completed_by_given(hass: HomeAssistant, setup_chore) -> None:
    """The given person wins over the user who called the action."""
    await setup_chore()
    hass.states.async_set(ANNA, "home", {"user_id": "user-anna"})
    context = Context(user_id="user-anna")
    assert await _complete(hass, context, completed_by=BEN) == BEN


async def test_completed_by_calling_user(hass: HomeAssistant, setup_chore) -> None:
    """Without completed_by, the person of the calling user is used."""
    await setup_chore()
    hass.states.async_set(BEN, "home", {"user_id": "user-ben"})
    hass.states.async_set(ANNA, "home", {"user_id": "user-anna"})
    assert await _complete(hass, Context(user_id="user-anna")) == ANNA


async def test_completed_by_unknown(hass: HomeAssistant, setup_chore) -> None:
    """Without a matching person, the previous person is not kept."""
    await setup_chore()
    hass.states.async_set(ANNA, "home", {"id": "anna"})  # Not linked to a user
    assert await _complete(hass, completed_by=ANNA) == ANNA
    assert await _complete(hass) is None
    assert await _complete(hass, completed_by=ANNA) == ANNA
    assert await _complete(hass, Context(user_id="someone")) is None


async def test_completed_by_must_be_person(hass: HomeAssistant, setup_chore) -> None:
    """Only a person entity is accepted."""
    await setup_chore()
    with pytest.raises(vol.Invalid):
        await _complete(hass, completed_by="light.kitchen")


async def test_completed_by_restored(hass: HomeAssistant, setup_chore) -> None:
    """The person is restored after a restart."""
    mock_restore_cache(
        hass,
        [
            State(
                CHORE,
                "6",
                {
                    const.ATTR_LAST_COMPLETED: "2026-01-05T10:00:00+00:00",
                    const.ATTR_LAST_COMPLETED_BY: ANNA,
                },
            )
        ],
    )
    await setup_chore()
    attributes = hass.states.get(CHORE).attributes
    assert attributes[const.ATTR_LAST_COMPLETED_BY] == ANNA


@needs_docs
async def test_documented_automation(hass: HomeAssistant, setup_chore, freezer) -> None:
    """The documented automation tells each owner about their due chores."""
    freezer.move_to("2026-01-06 07:59:00+00:00")
    await hass.config.async_set_time_zone("UTC")
    today = {const.CONF_START_DATE: "2026-01-06"}
    await setup_chore("Mop", owners=[ANNA], **today)
    await setup_chore("Vacuum", owners=[ANNA, BEN], **today)
    await setup_chore("Dust", **today)
    await setup_chore("Later", owners=[BEN], start_date="2026-01-08")
    calls = async_mock_service(hass, "notify", "send_message")

    blocks = re.findall(r"```yaml\n(.*?)```", DOCS.read_text("utf-8"), re.DOTALL)
    config = next(
        parsed for block in blocks if "automation" in (parsed := yaml.safe_load(block))
    )
    assert await async_setup_component(hass, "automation", config)
    await hass.async_block_till_done()

    freezer.move_to("2026-01-06 08:00:00+00:00")
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    messages = {
        call.data["entity_id"][0]: call.data["message"].split(": ")[1] for call in calls
    }
    assert messages == {
        "notify.anna_phone": "Mop, Vacuum",
        "notify.ben_phone": "Vacuum",
    }
    # Stop the daily timer
    await hass.services.async_call(
        "automation", "turn_off", {"entity_id": "all"}, blocking=True
    )


@needs_docs
async def test_documented_dashboard_template(hass: HomeAssistant, setup_chore) -> None:
    """The documented dashboard template lists the chores of one person."""
    await setup_chore("Mop", owners=[ANNA])
    await setup_chore("Vacuum", owners=[ANNA, BEN])
    await setup_chore("Dust")
    blocks = re.findall(r"```yaml\n(.*?)```", DOCS.read_text("utf-8"), re.DOTALL)
    views = next(
        parsed["views"]
        for block in blocks
        if "views" in (parsed := yaml.safe_load(block))
    )
    rendered = [
        Template(view["cards"][0]["content"], hass).async_render() for view in views
    ]
    assert rendered[0].count("\n- ") == 1  # One chore on each line
    assert "Mop" in rendered[0]
    assert "Vacuum" in rendered[0]
    assert "Mop" not in rendered[1]
    assert "Vacuum" in rendered[1]
    assert not any("Dust" in text for text in rendered)
