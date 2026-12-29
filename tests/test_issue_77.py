"""Tests for chores in YAML and the export action (#77)."""

from __future__ import annotations

import io
import json
from typing import Any

import pytest
import voluptuous as vol
from homeassistant.config import merge_packages_config
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.setup import async_setup_component
from homeassistant.helpers.json import json_bytes
from homeassistant.util.yaml import dump, parse_yaml
from pytest_homeassistant.common import MockConfigEntry

from custom_components.chore_helper import CONFIG_SCHEMA, const
from custom_components.chore_helper.schema import CHORE_SCHEMA
from custom_components.chore_helper.yaml_config import async_import_chores

pytestmark = pytest.mark.freeze_time("2026-01-06 12:00:00")

LITTER = """
chore_helper:
  chores:
    - unique_id: clean_litter
      name: Clean litter
      frequency: every-n-weeks
      period: 1
      chore_day: sat
      start_date: 2026-01-03
"""


def load(text: str) -> dict[str, Any]:
    """Parse YAML the way Home Assistant does."""
    return parse_yaml(io.StringIO(text))


def entries(hass: HomeAssistant) -> list[ConfigEntry]:
    """Return all chores."""
    return hass.config_entries.async_entries(const.DOMAIN)


async def setup_yaml(hass: HomeAssistant, text: str) -> None:
    """Start the integration with this configuration.yaml."""
    assert await async_setup_component(hass, const.DOMAIN, load(text))
    await hass.async_block_till_done()


async def import_yaml(hass: HomeAssistant, text: str) -> None:
    """Import again, as the next start does."""
    async_import_chores(hass, CONFIG_SCHEMA(load(text))[const.DOMAIN]["chores"])
    await hass.async_block_till_done()


async def export(hass: HomeAssistant) -> dict[str, Any]:
    """Call the export action."""
    return await hass.services.async_call(
        const.DOMAIN, "export", {}, blocking=True, return_response=True
    )


async def test_import_creates_loaded_chore(hass: HomeAssistant) -> None:
    """The example from the issue becomes a normal chore."""
    await setup_yaml(hass, LITTER)
    (entry,) = entries(hass)
    assert entry.title == "Clean litter"
    assert entry.unique_id == "clean_litter"
    state = hass.states.get("sensor.clean_litter")
    assert str(state.attributes["next_due_date"]) == "2026-01-03"
    # It can be stored, and is the same after a restart.
    stored = json.loads(json_bytes(entry.as_storage_fragment))
    assert stored["options"] == dict(entry.options)
    assert stored["data"] == dict(entry.data)
    assert type(entry.options["name"]) is str


async def test_import_many(hass: HomeAssistant) -> None:
    """Many chores are all created and loaded."""
    text = "chore_helper:\n  chores:\n" + "".join(
        f"    - {{unique_id: c{i}, name: Chore {i}, frequency: every-n-days, period: 2}}\n"
        for i in range(25)
    )
    await setup_yaml(hass, text)
    assert len(entries(hass)) == 25
    assert all(hass.states.get(f"sensor.chore_{i}") for i in range(25))


async def test_same_options_as_ui(hass: HomeAssistant) -> None:
    """The schema gives the same options as the forms."""
    assert await async_setup_component(hass, const.DOMAIN, {})
    flow = hass.config_entries.flow
    result = await flow.async_init(const.DOMAIN, context={"source": "user"})
    result = await flow.async_configure(
        result["flow_id"],
        {
            "name": "Clean litter",
            "frequency": "every-n-weeks",
            "icon_normal": "mdi:broom",
            "icon_tomorrow": "mdi:bell-outline",
            "icon_today": "mdi:bell",
            "icon_overdue": "mdi:bell-alert",
            "forecast_dates": 10,
            "hidden": False,
            "manual_update": False,
            "show_overdue_today": False,
        },
    )
    result = await flow.async_configure(
        result["flow_id"],
        {
            "period": 1,
            "chore_day": "sat",
            "first_week": 1,
            "first_month": "jan",
            "last_month": "dec",
            "start_date": "2026-01-03",
        },
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    options = CHORE_SCHEMA(
        {
            "name": "Clean litter",
            "frequency": "every-n-weeks",
            "period": 1,
            "chore_day": "sat",
            "start_date": "2026-01-03",
        }
    )
    assert options == dict(result["options"])
    assert {k: type(v) for k, v in options.items()} == {
        k: type(v) for k, v in result["options"].items()
    }


async def test_unchanged_yaml_keeps_ui_edit(hass: HomeAssistant, freezer) -> None:
    """A restart does nothing; only a changed YAML entry overwrites a UI edit."""
    text = LITTER.replace("      start_date: 2026-01-03\n", "")
    await setup_yaml(hass, text)
    (entry,) = entries(hass)
    assert entry.options["start_date"] == "2026-01-06"

    freezer.move_to("2026-01-20 12:00:00")
    modified = entry.modified_at
    await import_yaml(hass, text)
    assert entries(hass) == [entry]
    assert entry.modified_at == modified

    hass.config_entries.async_update_entry(
        entry, options={**entry.options, "period": 3.0}
    )
    await hass.async_block_till_done()
    await import_yaml(hass, text)
    assert entry.options["period"] == 3

    changed = text.replace("chore_day: sat", "chore_day: sun").replace(
        "name: Clean litter", "name: Litter box"
    )
    await import_yaml(hass, changed)
    assert entries(hass) == [entry]
    assert entry.options["period"] == 1
    assert entry.options["chore_day"] == "sun"
    assert entry.options["start_date"] == "2026-01-06"
    assert entry.title == entry.options["name"] == "Litter box"
    assert hass.states.get("sensor.clean_litter").name == "Litter box"


async def test_changed_yaml_at_start(hass: HomeAssistant) -> None:
    """A stored chore is updated before it is loaded."""
    entry = MockConfigEntry(
        domain=const.DOMAIN,
        title="Clean litter",
        unique_id="clean_litter",
        version=const.CONFIG_VERSION,
        data={"yaml": {"name": "Clean litter"}},
        options={"name": "Clean litter", "frequency": "blank"},
    )
    entry.add_to_hass(hass)
    await setup_yaml(hass, LITTER)
    assert entries(hass) == [entry]
    assert entry.options["frequency"] == "every-n-weeks"
    state = hass.states.get("sensor.clean_litter")
    assert str(state.attributes["next_due_date"]) == "2026-01-03"


async def test_removed_from_yaml_stays(hass: HomeAssistant, caplog) -> None:
    """A chore that is no longer in YAML is kept, without a warning."""
    await setup_yaml(hass, LITTER)
    caplog.clear()
    await import_yaml(hass, "chore_helper:\n  chores:\n")
    assert len(entries(hass)) == 1
    assert not [r for r in caplog.records if r.levelname in ("WARNING", "ERROR")]


async def test_package(hass: HomeAssistant) -> None:
    """Chores from configuration.yaml and a package are combined."""
    config = load(LITTER)
    package = load(LITTER.replace("clean_litter", "other"))
    await merge_packages_config(hass, config, {"cats": package})
    assert len(CONFIG_SCHEMA(config)[const.DOMAIN]["chores"]) == 2


def test_duplicate_unique_id() -> None:
    """Two entries with the same unique_id are rejected."""
    config = load(LITTER)
    config["chore_helper"]["chores"] *= 2
    with pytest.raises(vol.Invalid, match="'clean_litter' is used more than once"):
        CONFIG_SCHEMA(config)


async def test_error_names_option(hass: HomeAssistant, caplog) -> None:
    """The error in the log names the wrong option."""
    text = LITTER.replace("chore_day", "chore_dya")
    assert not await async_setup_component(hass, const.DOMAIN, load(text))
    assert "chore_dya" in caplog.text


def test_unique_id_required() -> None:
    """YAML needs a unique_id; the schema for one chore does not know it."""
    config = load(LITTER.replace("unique_id: clean_litter\n      ", ""))
    with pytest.raises(vol.Invalid, match="required key not provided.*unique_id"):
        CONFIG_SCHEMA(config)


@pytest.mark.parametrize(
    ("options", "message"),
    [
        ({"perod": 1}, "perod"),
        ({"period": None}, "whole number from 1 to 1000"),
        ({"period": 1.5}, "whole number from 1 to 1000"),
        ({"period": 0}, "whole number from 1 to 1000"),
        ({"frequency": "weekly"}, "frequency"),
        ({"name": " "}, "name"),
        ({"icon_today": "bell"}, "prefix:name"),
        ({"chore_day": "sat"}, "'chore_day' cannot be used with .*'every-n-days'"),
        ({"frequency": "blank"}, "'period' cannot be used with .*'blank'"),
        ({"frequency": "every-n-years", "date": "13/40"}, "mm/dd"),
        (
            {"frequency": "every-n-months", "chore_day": "sat", "day_of_month": 3},
            "either 'chore_day' or 'day_of_month'",
        ),
        (
            {"frequency": "every-n-months", "weekday_order_number": 2},
            "'weekday_order_number' needs 'chore_day'",
        ),
        ({"start_date": "tomorrow"}, "start_date"),
        ({"due_time": 66600}, "in quotes"),
        ({"due_time": "25:00"}, "in quotes"),
        ({"owners": ["light.kitchen"]}, "person"),
        ({"upcoming_days": 366}, "from 0 to 365"),
        ({"target_calendar": "sensor.x"}, "calendar"),
        ({"unique_id": "x"}, "unique_id"),
    ],
)
def test_invalid(options: dict[str, Any], message: str) -> None:
    """Wrong options give a message that says what is wrong."""
    chore = {"name": "Sweep", "frequency": "every-n-days", "period": 1, **options}
    with pytest.raises(vol.Invalid, match=message):
        CHORE_SCHEMA(chore)


def test_period_required() -> None:
    """The period has no default, as in the UI."""
    with pytest.raises(vol.Invalid, match="'period' is required"):
        CHORE_SCHEMA({"name": "Sweep", "frequency": "every-n-days"})


def test_new_options() -> None:
    """The new optional options are stored in their UI format."""
    options = CHORE_SCHEMA(
        {
            "name": "Sweep",
            "frequency": "blank",
            "due_time": "18:30",
            "notes": "Under the sofa",
            "owners": "person.anna",
            "upcoming_days": 7,
            "target_calendar": "calendar.family",
        }
    )
    assert options["due_time"] == "18:30:00"
    assert options["owners"] == ["person.anna"]
    assert options["upcoming_days"] == 7
    assert "start_date" not in options
    assert "first_month" not in options


CHORES: list[dict[str, Any]] = [
    {"frequency": "every-n-days", "period": 3, "first_month": "mar"},
    {"frequency": "after-n-weeks", "period": 2, "chore_day": "mon", "first_week": 4},
    {"frequency": "every-n-months", "period": 1, "day_of_month": 15},
    {
        "frequency": "every-n-months",
        "period": 1,
        "chore_day": "wed",
        "weekday_order_number": -1,
        "force_week_order_numbers": True,
        "due_date_offset": -2,
    },
    {"frequency": "every-n-years", "period": 1, "date": "05/01"},
    {
        "frequency": "blank",
        "icon_today": None,
        "hidden": True,
        "forecast_dates": 0,
        "due_time": "18:30:00",
        "notes": "Line 1\nLine 2: ä",
        "owners": ["person.anna", "person.ben"],
        "upcoming_days": 7,
        "target_calendar": "calendar.family",
    },
]


async def test_round_trip_to_new_system(hass: HomeAssistant) -> None:
    """Exported YAML creates chores with the same options."""
    originals = [CHORE_SCHEMA({"name": f"C{i}", **c}) for i, c in enumerate(CHORES)]
    for options in originals:
        entry = MockConfigEntry(
            domain=const.DOMAIN,
            title=options["name"],
            version=const.CONFIG_VERSION,
            options=options,
        )
        entry.add_to_hass(hass)
    assert await async_setup_component(hass, const.DOMAIN, {})
    await hass.async_block_till_done()
    text = dump(await export(hass))

    for entry in entries(hass):
        await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert not entries(hass)

    await import_yaml(hass, text)
    assert [dict(e.options) for e in entries(hass)] == originals
    assert dump(await export(hass)) == text


async def test_export_adopts_ui_chore(hass: HomeAssistant, setup_chore) -> None:
    """Exported YAML on the same system takes over the chore, without a copy."""
    entry = await setup_chore(
        chore_day="mon", weekday_order_number=None, first_week=2.0
    )
    response = await export(hass)
    (chore,) = response["chore_helper"]["chores"]
    assert chore["unique_id"] == entry.entry_id
    assert chore["period"] == 7
    assert "chore_day" not in chore
    assert "weekday_order_number" not in chore

    await import_yaml(hass, dump(response))
    assert entries(hass) == [entry]
    assert entry.unique_id == entry.entry_id
    assert hass.states.get("sensor.test_chore") is not None
    assert hass.states.get("sensor.test_chore_2") is None
    (again,) = (await export(hass))["chore_helper"]["chores"]
    assert again.items() >= chore.items()
