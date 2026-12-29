"""Tests for the upcoming attribute (issue #69)."""

from __future__ import annotations

from typing import Any

import pytest
from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType, InvalidData
from homeassistant.helpers.entity_component import async_update_entity
from homeassistant.helpers.template import Template

from custom_components.chore_helper import const

ENTITY_ID = "sensor.test_chore"

# Same template as in the documentation.
MARKDOWN_TEMPLATE = """
{%- set chores = integration_entities('chore_helper') | expand
     | selectattr('attributes.upcoming', 'defined')
     | selectattr('attributes.upcoming')
     | sort(attribute='attributes.next_due_date') %}
{%- for chore in chores %}
- **{{ chore.name }}**: {{ chore.attributes.next_due_date }}
  {%- if chore.attributes.overdue %} (overdue){% endif %}
{%- else %}
Nothing to do.
{%- endfor %}
"""


def _upcoming(hass: HomeAssistant) -> Any:
    state = hass.states.get(ENTITY_ID)
    assert state is not None
    return state.attributes[const.ATTR_UPCOMING]


@pytest.mark.parametrize(
    ("days", "start_date", "expected"),
    [
        # Today is 2026-01-10
        (5.0, "2026-01-16", False),
        (5.0, "2026-01-15", True),
        (5, "2026-01-15", True),
        (5.0, "2026-01-10", True),
        (5.0, "2026-01-08", True),
        (0.0, "2026-01-11", False),
        (0.0, "2026-01-10", True),
        (0.0, "2026-01-08", True),
        (None, "2026-12-01", True),
    ],
)
@pytest.mark.freeze_time("2026-01-10 12:00:00")
async def test_threshold(
    hass: HomeAssistant, setup_chore, days, start_date, expected
) -> None:
    """The attribute follows the number of days until the due date."""
    await setup_chore(
        **{const.CONF_UPCOMING_DAYS: days, const.CONF_START_DATE: start_date}
    )
    assert _upcoming(hass) is expected


@pytest.mark.freeze_time("2026-01-10 12:00:00")
async def test_without_option(hass: HomeAssistant, setup_chore) -> None:
    """Without the option every chore with a due date is upcoming."""
    await setup_chore(start_date="2026-12-01")
    assert _upcoming(hass) is True


@pytest.mark.parametrize("options", [{}, {const.CONF_UPCOMING_DAYS: 365.0}])
@pytest.mark.freeze_time("2026-01-10 12:00:00")
async def test_no_due_date(hass: HomeAssistant, setup_chore, options) -> None:
    """A chore without a due date is not upcoming."""
    await setup_chore(frequency="blank", **options)
    assert hass.states.get(ENTITY_ID).attributes[const.ATTR_NEXT_DATE] is None
    assert _upcoming(hass) is False


async def test_changes_with_date_and_completion(
    hass: HomeAssistant, setup_chore, freezer
) -> None:
    """The attribute turns on as the date gets close and off when completed."""
    freezer.move_to("2026-01-10 12:00:00")
    # Hidden: the calendar would leave a timer running for its next event
    await setup_chore(upcoming_days=2.0, start_date="2026-01-13", hidden=True)
    assert _upcoming(hass) is False

    freezer.move_to("2026-01-11 12:00:00")
    await async_update_entity(hass, ENTITY_ID)
    assert _upcoming(hass) is True

    freezer.move_to("2026-01-13 12:00:00")
    await hass.services.async_call(
        const.DOMAIN, "complete", {"entity_id": ENTITY_ID}, blocking=True
    )
    await async_update_entity(hass, ENTITY_ID)
    assert _upcoming(hass) is False


async def _submit_options(hass: HomeAssistant, entry, **extra: Any) -> None:
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {const.CONF_FREQUENCY: "every-n-days", **extra}
    )
    assert result["step_id"] == "detail"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {const.CONF_PERIOD: 7, const.CONF_START_DATE: "2026-01-20"},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()


@pytest.mark.freeze_time("2026-01-10 12:00:00")
async def test_options_flow_set_and_clear(hass: HomeAssistant, setup_chore) -> None:
    """The option can be set and cleared again."""
    entry = await setup_chore(start_date="2026-01-20")
    assert _upcoming(hass) is True

    await _submit_options(hass, entry, upcoming_days=3)
    assert entry.options[const.CONF_UPCOMING_DAYS] == 3
    assert _upcoming(hass) is False

    await _submit_options(hass, entry)
    assert const.CONF_UPCOMING_DAYS not in entry.options
    assert _upcoming(hass) is True


@pytest.mark.parametrize("extra", [{}, {const.CONF_UPCOMING_DAYS: 3}])
@pytest.mark.freeze_time("2026-01-10 12:00:00")
async def test_config_flow(hass: HomeAssistant, extra) -> None:
    """The option is optional when creating a chore, within 0-365."""
    result = await hass.config_entries.flow.async_init(
        const.DOMAIN, context={"source": SOURCE_USER}
    )
    general = {"name": "Test chore", const.CONF_FREQUENCY: "every-n-days"}
    for invalid in (-1, 366):
        with pytest.raises(InvalidData):
            await hass.config_entries.flow.async_configure(
                result["flow_id"], {**general, const.CONF_UPCOMING_DAYS: invalid}
            )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**general, **extra}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {const.CONF_PERIOD: 7, const.CONF_START_DATE: "2026-01-20"},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["options"].get(const.CONF_UPCOMING_DAYS) == extra.get(
        const.CONF_UPCOMING_DAYS
    )
    await hass.async_block_till_done()
    assert _upcoming(hass) is (not extra)


@pytest.mark.freeze_time("2026-01-10 12:00:00")
async def test_documented_template(hass: HomeAssistant, setup_chore) -> None:
    """The documented template lists only upcoming chores, soonest first."""
    template = Template(MARKDOWN_TEMPLATE, hass)
    await setup_chore("Gutter", upcoming_days=5.0, start_date="2026-03-01")
    assert template.async_render().strip() == "Nothing to do."

    await setup_chore("Microwave", upcoming_days=5.0, start_date="2026-01-12")
    await setup_chore("Floor", upcoming_days=5.0, start_date="2026-01-08")
    assert template.async_render().strip().splitlines() == [
        "- **Floor**: 2026-01-08 (overdue)",
        "- **Microwave**: 2026-01-12",
    ]
