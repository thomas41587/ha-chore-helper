"""Serve the dashboard card and load it in the Home Assistant frontend."""

from __future__ import annotations

import hashlib
from pathlib import Path

from homeassistant.core import HomeAssistant
from homeassistant.util.hass_dict import HassKey

from .const import DOMAIN

CARD_PATH = Path(__file__).parent / "frontend" / "chore-helper-card.js"
CARD_URL = f"/{DOMAIN}/{CARD_PATH.name}"

DATA_CARD_REGISTERED: HassKey[bool] = HassKey(f"{DOMAIN}_card_registered")


def _card_version() -> str:
    """Return a version that changes whenever the card file changes."""
    return hashlib.sha256(CARD_PATH.read_bytes()).hexdigest()[:12]


async def async_register_card(hass: HomeAssistant) -> None:
    """Make the card available on all dashboards, once per Home Assistant run."""
    if DATA_CARD_REGISTERED in hass.data or not (
        {"frontend", "http"} <= hass.config.components
    ):
        return
    hass.data[DATA_CARD_REGISTERED] = True

    # Already loaded at this point, and not needed without the frontend.
    from homeassistant.components.frontend import add_extra_js_url
    from homeassistant.components.http import StaticPathConfig

    version = await hass.async_add_executor_job(_card_version)
    # Browsers may cache the file: the version in the URL changes with it.
    await hass.http.async_register_static_paths(
        [StaticPathConfig(CARD_URL, str(CARD_PATH), cache_headers=True)]
    )
    add_extra_js_url(hass, f"{CARD_URL}?v={version}")
