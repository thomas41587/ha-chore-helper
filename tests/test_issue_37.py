"""Tests for the create action (#37)."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest
import voluptuous as vol
from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.service import async_get_all_descriptions
from homeassistant.setup import async_setup_component

from custom_components.chore_helper import const

pytestmark = pytest.mark.freeze_time("2026-01-06 12:00:00")


@pytest.fixture(autouse=True)
async def setup_integration(hass: HomeAssistant) -> None:
    """Load the integration, so that its actions exist."""
    assert await async_setup_component(hass, const.DOMAIN, {})


async def create(hass: HomeAssistant, **data: Any) -> str:
    """Call the action and return the new entity ID."""
    response = await hass.services.async_call(
        const.DOMAIN, "create", data, blocking=True, return_response=True
    )
    await hass.async_block_till_done()
    return response["entity_id"]


def newest_options(hass: HomeAssistant) -> dict[str, Any]:
    """Return the options of the chore that was created last."""
    return dict(hass.config_entries.async_entries(const.DOMAIN)[-1].options)


def fill_form(schema: vol.Schema, user_input: dict[str, Any]) -> dict[str, Any]:
    """Add the values that the frontend fills into the form in advance."""
    prefilled = {
        str(key): key.description["suggested_value"]
        for key in schema.schema
        if key.description and "suggested_value" in key.description
    }
    return {
        key: value.isoformat() if isinstance(value, date) else value
        for key, value in (prefilled | user_input).items()
    }


async def create_in_ui(
    hass: HomeAssistant, general: dict[str, Any], detail: dict[str, Any]
) -> None:
    """Create a chore through both steps of the config flow."""
    result = await hass.config_entries.flow.async_init(
        const.DOMAIN, context={"source": SOURCE_USER}
    )
    for user_input in (general, detail):
        assert result["type"] is FlowResultType.FORM
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], fill_form(result["data_schema"], user_input)
        )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()


async def test_name_is_enough(hass: HomeAssistant) -> None:
    """Only a name gives a daily chore that starts today."""
    entity_id = await create(hass, name="Sweep floor")
    assert entity_id == "sensor.sweep_floor"
    state = hass.states.get(entity_id)
    assert state.attributes["next_due_date"] == date(2026, 1, 6)
    options = newest_options(hass)
    assert options["frequency"] == "every-n-days"
    assert options["period"] == 1
    assert options["start_date"] == "2026-01-06"


async def test_response_is_optional(hass: HomeAssistant) -> None:
    """The action also works when nobody asks for the response."""
    assert (
        await hass.services.async_call(
            const.DOMAIN, "create", {"name": "Sweep"}, blocking=True
        )
        is None
    )
    assert hass.states.get("sensor.sweep") is not None


async def test_same_name_returns_the_new_entity(hass: HomeAssistant) -> None:
    """A second chore with the same name reports its own entity ID."""
    assert await create(hass, name="Sweep") == "sensor.sweep"
    assert await create(hass, name="Sweep") == "sensor.sweep_2"


@pytest.mark.parametrize(
    ("frequency", "detail"),
    [
        ("every-n-days", {"period": 3}),
        ("after-n-weeks", {"period": 2, "chore_day": "sat"}),
        ("every-n-months", {"period": 1, "day_of_month": 15}),
        ("every-n-months", {"period": 1, "chore_day": "mon"}),
        ("every-n-years", {"period": 1, "date": "06/01"}),
        ("blank", {}),
    ],
)
async def test_same_format_as_ui(
    hass: HomeAssistant, frequency: str, detail: dict[str, Any]
) -> None:
    """The action stores what the UI stores, including the number types."""
    await create_in_ui(
        hass,
        {"name": "Chore", "frequency": frequency, "icon_normal": "mdi:cat"},
        detail,
    )
    from_ui = newest_options(hass)
    await create(hass, name="Chore", frequency=frequency, icon="mdi:cat", **detail)
    from_action = newest_options(hass)
    assert from_action == from_ui
    assert {k: type(v) for k, v in from_action.items()} == {
        k: type(v) for k, v in from_ui.items()
    }
    assert len(hass.config_entries.async_entries(const.DOMAIN)) == 2


async def test_extra_fields(hass: HomeAssistant) -> None:
    """The remaining fields are stored under their option names."""
    await create(
        hass,
        name="Bins",
        due_time="18:30",
        notes="Blue bin\nand paper",
        owners="person.anna",
        upcoming_days="3",
        start_date="2026-02-01",
    )
    options = newest_options(hass)
    assert options[const.CONF_DUE_TIME] == "18:30:00"
    assert options[const.CONF_NOTES] == "Blue bin\nand paper"
    assert options[const.CONF_OWNERS] == ["person.anna"]
    assert options[const.CONF_UPCOMING_DAYS] == 3
    assert options[const.CONF_START_DATE] == "2026-02-01"


async def test_empty_fields_count_as_missing(hass: HomeAssistant) -> None:
    """Scripts can pass on fields that the user left empty."""
    await create(
        hass,
        name="  Sweep ",
        frequency="",
        period=None,
        start_date="",
        chore_day="",
        day_of_month=None,
        date="",
        icon="",
        due_time="",
        notes="",
        owners=[],
        upcoming_days="",
    )
    options = newest_options(hass)
    await create(hass, name="Sweep")
    assert options == newest_options(hass)
    assert options["name"] == "Sweep"


@pytest.mark.parametrize(
    "data",
    [
        {},
        {"name": " "},
        {"name": "A", "frequency": "daily"},
        {"name": "A", "period": 0},
        {"name": "A", "period": 1.5},
        {"name": "A", "period": "nan"},
        {"name": "A", "start_date": "tomorrow"},
        {"name": "A", "icon": "broom"},
        {"name": "A", "due_time": "25:00"},
        {"name": "A", "upcoming_days": -1},
        {"name": "A", "unknown": 1},
        {"name": "A", "frequency": "every-n-weeks", "chore_day": "monday"},
        {"name": "A", "frequency": "every-n-months", "day_of_month": 32},
        {"name": "A", "frequency": "every-n-years", "date": "13/01"},
        # Fields that the frequency does not use
        {"name": "A", "chore_day": "mon"},
        {"name": "A", "frequency": "every-n-weeks", "day_of_month": 1},
        {"name": "A", "frequency": "every-n-months", "date": "06/01"},
    ],
)
async def test_invalid_data(hass: HomeAssistant, data: dict[str, Any]) -> None:
    """Invalid data is refused and creates nothing."""
    with pytest.raises(vol.Invalid):
        await create(hass, **data)
    assert not hass.config_entries.async_entries(const.DOMAIN)


async def test_failed_setup_is_reported(hass: HomeAssistant, monkeypatch) -> None:
    """The caller gets an error when the new chore does not load."""

    async def fail(*_: Any) -> bool:
        return False

    monkeypatch.setattr("custom_components.chore_helper.async_setup_entry", fail)
    with pytest.raises(HomeAssistantError):
        await create(hass, name="Sweep")


async def test_non_admin_can_create_but_not_use_the_config_flow(
    hass: HomeAssistant, hass_ws_client, hass_client, hass_read_only_access_token
) -> None:
    """A user without administrator rights can call the action."""
    assert await async_setup_component(hass, "config", {})
    http = await hass_client(hass_read_only_access_token)
    response = await http.post(
        "/api/config/config_entries/flow", json={"handler": const.DOMAIN}
    )
    assert response.status in (401, 403)

    client = await hass_ws_client(hass, hass_read_only_access_token)
    await client.send_json_auto_id(
        {
            "type": "call_service",
            "domain": const.DOMAIN,
            "service": "create",
            "service_data": {"name": "Sweep"},
            "return_response": True,
        }
    )
    message = await client.receive_json()
    assert message["success"], message
    assert message["result"]["response"] == {"entity_id": "sensor.sweep"}


async def test_fields_have_selectors(hass: HomeAssistant) -> None:
    """Every field of the action has a selector in the UI."""
    descriptions = await async_get_all_descriptions(hass)
    description = descriptions[const.DOMAIN]["create"]
    assert description["response"] == {"optional": True}
    assert set(description["fields"]) == {
        "name",
        "frequency",
        "period",
        "start_date",
        "chore_day",
        "day_of_month",
        "date",
        "icon",
        "due_time",
        "notes",
        "owners",
        "upcoming_days",
    }
    assert all("selector" in field for field in description["fields"].values())


async def test_documented_dashboard_scripts(hass: HomeAssistant) -> None:
    """The scripts in the documentation work."""
    assert await async_setup_component(
        hass, "input_text", {"input_text": {"new_chore_name": {"name": "New chore"}}}
    )
    assert await async_setup_component(
        hass,
        "input_number",
        {"input_number": {"new_chore_days": {"min": 1, "max": 365, "initial": 7}}},
    )
    assert await async_setup_component(
        hass,
        "script",
        {
            "script": {
                "add_chore_from_dashboard": {
                    "sequence": [
                        {
                            "condition": "template",
                            "value_template": "{{ states('input_text.new_chore_name')"
                            " | trim not in ['', 'unknown', 'unavailable'] }}",
                        },
                        {
                            "action": "chore_helper.create",
                            "data": {
                                "name": "{{ states('input_text.new_chore_name') }}",
                                "period": "{{ states('input_number.new_chore_days') }}",
                            },
                        },
                        {
                            "action": "input_text.set_value",
                            "target": {"entity_id": "input_text.new_chore_name"},
                            "data": {"value": ""},
                        },
                    ]
                },
                "add_chore": {
                    "fields": {"name": {"required": True}, "chore_day": {}},
                    "sequence": [
                        {
                            "action": "chore_helper.create",
                            "data": {
                                "name": "{{ name }}",
                                "frequency": "{{ frequency | default('') }}",
                                "period": "{{ period | default('') }}",
                                "chore_day": "{{ chore_day | default('') }}",
                                "notes": "{{ notes | default('') }}",
                            },
                        }
                    ],
                },
            }
        },
    )
    # An empty name creates nothing
    await hass.services.async_call("script", "add_chore_from_dashboard", blocking=True)
    assert not hass.config_entries.async_entries(const.DOMAIN)

    await hass.services.async_call(
        "input_text",
        "set_value",
        {"entity_id": "input_text.new_chore_name", "value": "Clean oven"},
        blocking=True,
    )
    await hass.services.async_call("script", "add_chore_from_dashboard", blocking=True)
    assert hass.states.get("sensor.clean_oven") is not None
    assert newest_options(hass)["period"] == 7
    assert hass.states.get("input_text.new_chore_name").state == ""

    await hass.services.async_call(
        "script",
        "add_chore",
        {"name": "Mop", "frequency": "every-n-weeks", "chore_day": "sat"},
        blocking=True,
    )
    assert hass.states.get("sensor.mop") is not None
    assert newest_options(hass)["chore_day"] == "sat"
