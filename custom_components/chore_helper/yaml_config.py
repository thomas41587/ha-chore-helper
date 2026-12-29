"""Import chores from YAML and export them in the same form."""

from __future__ import annotations

from typing import Any

import homeassistant.helpers.config_validation as cv
import voluptuous as vol
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_NAME, CONF_UNIQUE_ID
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)

from . import const
from .const import LOGGER
from .create import async_create_chore
from .schema import CHORE_SCHEMA, ICON_KEYS, OPTION_KEYS, key_applies

CONF_CHORES = "chores"


def _yaml_chore(value: Any) -> dict[str, Any]:
    """Validate a chore, but keep it as written.

    The import must know which options were given and which are defaults.
    """
    if not isinstance(value, dict):
        raise vol.Invalid("expected a chore with unique_id, name and frequency")
    if CONF_UNIQUE_ID not in value:
        raise vol.RequiredFieldInvalid(
            "required key not provided", path=[CONF_UNIQUE_ID]
        )
    chore = dict(value)
    try:
        unique_id = str(cv.string(chore.pop(CONF_UNIQUE_ID))).strip()
    except vol.Invalid as err:
        raise vol.Invalid("must be a text", path=[CONF_UNIQUE_ID]) from err
    if not unique_id:
        raise vol.Invalid("must not be empty", path=[CONF_UNIQUE_ID])
    CHORE_SCHEMA(chore)
    return {CONF_UNIQUE_ID: unique_id, **chore}


def _different_unique_ids(chores: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Reject a unique_id that is used twice."""
    seen: set[str] = set()
    for index, chore in enumerate(chores):
        if (unique_id := chore[CONF_UNIQUE_ID]) in seen:
            raise vol.Invalid(
                f"unique_id '{unique_id}' is used more than once",
                path=[index, CONF_UNIQUE_ID],
            )
        seen.add(unique_id)
    return chores


CONFIG_SCHEMA = vol.Schema(
    {
        const.DOMAIN: vol.Schema(
            {
                vol.Optional(CONF_CHORES, default=[]): vol.All(
                    cv.ensure_list, [_yaml_chore], _different_unique_ids
                )
            }
        )
    },
    extra=vol.ALLOW_EXTRA,
)


@callback
def async_import_chores(hass: HomeAssistant, chores: list[dict[str, Any]]) -> None:
    """Create new chores and update those whose YAML changed since the last import."""
    new: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for chore in chores:
        given = dict(chore)
        unique_id = given.pop(CONF_UNIQUE_ID)
        options = CHORE_SCHEMA(given)
        # Without defaults: the default start date is different every day.
        source = {str(key): options.get(key) for key in given}

        entry = hass.config_entries.async_entry_for_domain_unique_id(
            const.DOMAIN, unique_id
        )
        if entry is None:
            # A chore made in the UI is exported with its entry ID.
            entry = hass.config_entries.async_get_entry(unique_id)
            if entry is not None and entry.domain != const.DOMAIN:
                entry = None
        if entry is None:
            new.append((options, {CONF_UNIQUE_ID: unique_id, "source": source}))
        elif entry.data.get(const.CONF_YAML) != source:
            if const.CONF_START_DATE in options and const.CONF_START_DATE not in given:
                options[const.CONF_START_DATE] = (
                    entry.options.get(const.CONF_START_DATE)
                    or options[const.CONF_START_DATE]
                )
            LOGGER.debug("Updating chore %s from YAML", unique_id)
            hass.config_entries.async_update_entry(
                entry,
                unique_id=unique_id,
                title=options[CONF_NAME],
                data={**entry.data, const.CONF_YAML: source},
                options=options,
            )

    async def create() -> None:
        for options, yaml in new:
            LOGGER.debug("Creating chore %s from YAML", yaml[CONF_UNIQUE_ID])
            await async_create_chore(hass, {**options, const.CONF_YAML: yaml})

    if new:
        # Not awaited: a new entry waits until the setup of the integration is done.
        hass.async_create_task(create(), "chore_helper YAML import")


def _export_chore(entry: ConfigEntry) -> dict[str, Any]:
    """Return a chore as it can be written in YAML."""
    options = {**entry.options, CONF_NAME: entry.title}
    frequency = options.get(const.CONF_FREQUENCY)

    # Leave out options that are stored but have no effect.
    if options.get(const.CONF_CHORE_DAY) in (None, "0"):
        options.pop(const.CONF_WEEKDAY_ORDER_NUMBER, None)
        options.pop(const.CONF_FORCE_WEEK_NUMBERS, None)
    else:
        options.pop(const.CONF_DAY_OF_MONTH, None)
    # An option that is not stored does not always mean its default.
    options.setdefault(const.CONF_FORECAST_DATES, 0)
    for key in ICON_KEYS:
        options[key] = options.get(key) or None

    chore: dict[str, Any] = {CONF_UNIQUE_ID: entry.unique_id or entry.entry_id}
    for key in OPTION_KEYS:
        value = options.get(key)
        if not key_applies(key, frequency) or (value is None and key not in ICON_KEYS):
            continue
        if isinstance(value, float) and value.is_integer():
            value = int(value)
        chore[key] = value

    try:
        _yaml_chore(chore)
    except vol.Invalid as err:
        LOGGER.warning(
            "The exported chore %s must be corrected before use in YAML: %s",
            entry.title,
            err,
        )
    return chore


@callback
def async_register_export(hass: HomeAssistant) -> None:
    """Register the export action."""

    async def handle_export(_: ServiceCall) -> ServiceResponse:
        """Return all chores in the form of configuration.yaml."""
        return {
            const.DOMAIN: {
                CONF_CHORES: [
                    _export_chore(entry)
                    for entry in hass.config_entries.async_entries(const.DOMAIN)
                ]
            }
        }

    hass.services.async_register(
        const.DOMAIN,
        "export",
        handle_export,
        schema=vol.Schema({}),
        supports_response=SupportsResponse.ONLY,
    )
