"""Tests for the optional notes of a chore (#34)."""

from __future__ import annotations

import json
from datetime import timedelta

import pytest
from homeassistant.components.recorder.db_schema import StateAttributes
from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import EVENT_STATE_CHANGED
from homeassistant.core import Event, HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.template import Template
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import async_capture_events, async_fire_time_changed

from custom_components.chore_helper import const

ENTITY_ID = "sensor.test_chore"
CALENDAR_ID = "calendar.chores"
NOTES = "Mix 100 ml vinegar with 1 l water.\nWipe, then rinse."

# The Markdown card from the documentation.
CARD = """\
{% for chore in states.sensor
   | selectattr('attributes.device_class', 'eq', 'chore_helper__schedule')
   | selectattr('attributes.notes')
   if chore.state | int(1) <= 0 %}
### {{ chore.name }}

{{ chore.attributes.notes }}

{% endfor %}
"""


def _recorded_attributes(event: Event) -> dict:
    """Return the attributes the recorder would store for a state change."""
    return json.loads(StateAttributes.shared_attrs_bytes_from_event(event, None))


async def _calendar_events(hass: HomeAssistant) -> list[dict]:
    """Return the events of the chore calendar."""
    response = await hass.services.async_call(
        "calendar",
        "get_events",
        {
            "entity_id": CALENDAR_ID,
            "start_date_time": "2026-01-01 00:00:00",
            "end_date_time": "2026-02-01 00:00:00",
        },
        blocking=True,
        return_response=True,
    )
    return response[CALENDAR_ID]["events"]


@pytest.mark.freeze_time("2026-01-06 12:00:00")
async def test_notes_attribute_and_calendar(
    hass: HomeAssistant, setup_chore, freezer
) -> None:
    """The notes are an attribute and the description of the events."""
    await setup_chore(**{const.CONF_NOTES: NOTES})
    assert hass.states.get(ENTITY_ID).attributes[const.ATTR_NOTES] == NOTES

    events = await _calendar_events(hass)
    assert events
    assert all(event["description"] == NOTES for event in events)

    freezer.tick(timedelta(minutes=2))
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done()
    assert hass.states.get(CALENDAR_ID).attributes["description"] == NOTES


@pytest.mark.freeze_time("2026-01-06 12:00:00")
@pytest.mark.parametrize("options", [{}, {"notes": ""}, {"notes": " \n"}])
async def test_without_notes(hass: HomeAssistant, setup_chore, options) -> None:
    """Without notes the attribute is None and events have no description."""
    await setup_chore(**options)
    attributes = hass.states.get(ENTITY_ID).attributes
    assert const.ATTR_NOTES in attributes
    assert attributes[const.ATTR_NOTES] is None

    events = await _calendar_events(hass)
    assert events
    assert all(event.get("description") is None for event in events)


@pytest.mark.freeze_time("2026-01-06 12:00:00")
async def test_notes_are_not_recorded(
    hass: HomeAssistant, setup_chore, freezer
) -> None:
    """The recorder skips the notes of the chore and of the calendar."""
    changes = async_capture_events(hass, EVENT_STATE_CHANGED)
    await setup_chore(**{const.CONF_NOTES: NOTES})
    freezer.tick(timedelta(minutes=2))
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done()

    for entity_id, attribute, kept in (
        (ENTITY_ID, const.ATTR_NOTES, const.ATTR_NEXT_DATE),
        (CALENDAR_ID, "description", "message"),
    ):
        with_notes = [
            event
            for event in changes
            if event.data["entity_id"] == entity_id
            and event.data["new_state"].attributes.get(attribute) == NOTES
        ]
        assert with_notes, entity_id
        for event in with_notes:
            recorded = _recorded_attributes(event)
            assert attribute not in recorded
            assert kept in recorded


async def test_config_flow(hass: HomeAssistant) -> None:
    """Notes can be entered when a chore is created."""
    result = await hass.config_entries.flow.async_init(
        const.DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"name": "Sweep", "frequency": "every-n-days", "notes": NOTES},
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"period": 7, "start_date": "2026-01-05"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["options"][const.CONF_NOTES] == NOTES


@pytest.mark.parametrize("cleared", [{}, {"notes": ""}])
async def test_options_flow_clears_notes(
    hass: HomeAssistant, setup_chore, cleared
) -> None:
    """Notes are suggested in the options, and can be removed again."""
    entry = await setup_chore(**{const.CONF_NOTES: NOTES})
    result = await hass.config_entries.options.async_init(entry.entry_id)
    key = next(k for k in result["data_schema"].schema if k == const.CONF_NOTES)
    assert key.description == {"suggested_value": NOTES}

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"frequency": "every-n-days", **cleared}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"period": 7, "start_date": "2026-01-05"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert not entry.options.get(const.CONF_NOTES)
    assert hass.states.get(ENTITY_ID).attributes[const.ATTR_NOTES] is None


@pytest.mark.freeze_time("2026-01-05 12:00:00")
async def test_documented_card(hass: HomeAssistant, setup_chore) -> None:
    """The card lists the notes of due chores only."""
    hass.states.async_set("sensor.other", "0")
    await setup_chore("Due", notes=NOTES)
    await setup_chore("Due without notes")
    await setup_chore("Later", notes="Not yet", start_date="2026-01-08")
    text = Template(CARD, hass).async_render()
    assert "### Due\n" in text
    assert NOTES in text
    assert "Due without notes" not in text
    assert "Not yet" not in text
