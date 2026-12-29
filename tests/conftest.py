"""Global fixtures for the Chore Helper integration."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

import pytest
from homeassistant.core import HomeAssistant
from pytest_homeassistant.common import MockConfigEntry

from custom_components.chore_helper import const

type SetupChore = Callable[..., Awaitable[MockConfigEntry]]


@pytest.fixture
def setup_chore(hass: HomeAssistant) -> SetupChore:
    """Return a function that creates a chore and waits until it is loaded.

    The entity ID is `sensor.` plus the slug of the name.
    """

    async def _setup(name: str = "Test chore", **options: Any) -> MockConfigEntry:
        entry = MockConfigEntry(
            domain=const.DOMAIN,
            title=name,
            version=const.CONFIG_VERSION,
            options={
                "name": name,
                const.CONF_FREQUENCY: "every-n-days",
                const.CONF_PERIOD: 7,
                const.CONF_START_DATE: "2026-01-05",
                const.CONF_FORECAST_DATES: 10,
                const.CONF_ICON_NORMAL: const.DEFAULT_ICON_NORMAL,
                const.CONF_ICON_TODAY: const.DEFAULT_ICON_TODAY,
                const.CONF_ICON_TOMORROW: const.DEFAULT_ICON_TOMORROW,
                const.CONF_ICON_OVERDUE: const.DEFAULT_ICON_OVERDUE,
                **options,
            },
        )
        entry.add_to_hass(hass)
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        return entry

    return _setup
