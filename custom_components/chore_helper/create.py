"""Create chores without the UI, for the create action and YAML."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import SOURCE_IMPORT, ConfigEntry
from homeassistant.core import HomeAssistant

from . import const


async def async_create_chore(
    hass: HomeAssistant, options: dict[str, Any]
) -> ConfigEntry:
    """Create a chore from validated options, in the format the UI stores."""
    result = await hass.config_entries.flow.async_init(
        const.DOMAIN, context={"source": SOURCE_IMPORT}, data=options
    )
    return result["result"]
