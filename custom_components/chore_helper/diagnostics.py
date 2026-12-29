"""Diagnostics support for Chore Helper."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from . import const


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant,
    entry: ConfigEntry,
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    entities = hass.data[const.DOMAIN][const.SENSOR_PLATFORM]
    # There is no entity when the chore or its entity is disabled
    chore = next(
        (
            entity
            for entity in entities.values()
            if entity.config_entry.entry_id == entry.entry_id
        ),
        None,
    )
    return {
        "entity_id": chore.entity_id if chore else None,
        "state": chore.state if chore else None,
        "attributes": chore.extra_state_attributes if chore else None,
        "config_entry": entry.as_dict(),
    }
