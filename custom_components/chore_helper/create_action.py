"""The create action, which adds a chore without the UI.

Every user may call it, also users who are not administrators. For that reason it
can only add chores: changing and deleting them stays with the administrators.
"""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.const import CONF_ENTITY_ID
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er

from . import const
from .create import async_create_chore
from .schema import CHORE_SCHEMA

SERVICE_CREATE = "create"
CONF_ICON = "icon"


def _drop_empty(data: dict[str, Any]) -> dict[str, Any]:
    """Treat empty fields as missing, so that scripts can pass on empty inputs."""
    return {
        key: value for key, value in data.items() if value not in (None, "", [], {})
    }


def _add_defaults(data: dict[str, Any]) -> dict[str, Any]:
    """Allow the short form of the action, then use the same names as the UI."""
    if CONF_ICON in data:
        if const.CONF_ICON_NORMAL in data:
            raise vol.Invalid(
                f"use either '{CONF_ICON}' or '{const.CONF_ICON_NORMAL}'",
                path=[CONF_ICON],
            )
        data[const.CONF_ICON_NORMAL] = data.pop(CONF_ICON)
    frequency = data.setdefault(const.CONF_FREQUENCY, const.DEFAULT_FREQUENCY)
    if frequency in const.BLANK_FREQUENCY:
        # A manual chore has no schedule
        data.pop(const.CONF_PERIOD, None)
        data.pop(const.CONF_START_DATE, None)
    else:
        data.setdefault(const.CONF_PERIOD, const.DEFAULT_PERIOD)
    return data


# Returns the options that the UI stores for the same input
CREATE_SCHEMA = vol.Schema(vol.All(dict, _drop_empty, _add_defaults, CHORE_SCHEMA))


async def _async_handle_create(call: ServiceCall) -> ServiceResponse:
    """Create a chore and return its entity ID."""
    entry = await async_create_chore(call.hass, dict(call.data))
    entity_id = next(
        (
            entity.entity_id
            for entity in er.async_entries_for_config_entry(
                er.async_get(call.hass), entry.entry_id
            )
            if entity.domain == const.SENSOR_PLATFORM
        ),
        None,
    )
    if entity_id is None:
        raise HomeAssistantError(
            f"The chore {entry.title} was stored, but it could not be loaded. "
            "See the log for the reason"
        )
    return {CONF_ENTITY_ID: entity_id} if call.return_response else None


@callback
def async_register_create_action(hass: HomeAssistant) -> None:
    """Register the create action."""
    hass.services.async_register(
        const.DOMAIN,
        SERVICE_CREATE,
        _async_handle_create,
        schema=CREATE_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
