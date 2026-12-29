"""Tests for the dashboard card (#35)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from unittest.mock import Mock

import pytest
from homeassistant.components.frontend import DATA_EXTRA_MODULE_URL, UrlManager
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component

from custom_components.chore_helper.frontend_card import (
    CARD_PATH,
    CARD_URL,
    async_register_card,
)

NODE = shutil.which("node")


@pytest.fixture
async def frontend_urls(hass: HomeAssistant) -> UrlManager:
    """Load http, and the part of the frontend that keeps the extra modules.

    The built frontend is not installed in the test environment.
    """
    assert await async_setup_component(hass, "http", {})
    manager = hass.data[DATA_EXTRA_MODULE_URL] = UrlManager(Mock(), [])
    hass.config.components.add("frontend")
    return manager


async def test_card_is_served_and_loaded(
    hass: HomeAssistant, frontend_urls: UrlManager, hass_client_no_auth
) -> None:
    """The card is loaded by the frontend from a URL that can be cached."""
    assert await async_setup_component(hass, "chore_helper", {})

    (url,) = frontend_urls.urls
    assert url.startswith(f"{CARD_URL}?v=")

    client = await hass_client_no_auth()
    response = await client.get(url)
    assert response.status == 200
    assert "javascript" in response.content_type
    assert "max-age" in response.headers["Cache-Control"]
    assert await response.read() == CARD_PATH.read_bytes()


async def test_card_is_registered_once(
    hass: HomeAssistant, frontend_urls: UrlManager, setup_chore
) -> None:
    """More chores or a second call do not register the card again."""
    await setup_chore("One")
    await setup_chore("Two")
    await async_register_card(hass)

    assert len(frontend_urls.urls) == 1
    routes = [
        route
        for route in hass.http.app.router.routes()
        if route.resource is not None
        and route.resource.canonical == CARD_URL
        and route.method == "GET"
    ]
    assert len(routes) == 1


async def test_without_frontend(hass: HomeAssistant) -> None:
    """The integration works when the frontend is not loaded."""
    assert await async_setup_component(hass, "chore_helper", {})
    assert DATA_EXTRA_MODULE_URL not in hass.data
    assert hass.services.has_service("chore_helper", "complete")


@pytest.mark.freeze_time("2026-01-05 12:00:00")
async def test_actions_used_by_the_card(hass: HomeAssistant, setup_chore) -> None:
    """The two actions the card calls update the state right away."""
    assert await async_setup_component(hass, "homeassistant", {})
    await setup_chore("Mop")
    target = {"entity_id": "sensor.mop"}
    assert str(hass.states.get("sensor.mop").attributes["next_due_date"]) == (
        "2026-01-05"
    )

    await hass.services.async_call("chore_helper", "complete", target, blocking=True)
    await hass.services.async_call(
        "homeassistant", "update_entity", target, blocking=True
    )
    assert str(hass.states.get("sensor.mop").attributes["next_due_date"]) == (
        "2026-01-12"
    )


@pytest.mark.skipif(NODE is None, reason="Node.js is not installed")
def test_card_logic() -> None:
    """The JavaScript tests pass."""
    result = subprocess.run(
        [NODE, "--test", str(Path(__file__).parent / "chore_helper_card.test.mjs")],
        capture_output=True,
        check=False,
        encoding="utf-8",
        timeout=60,
    )
    assert result.returncode == 0, result.stdout + result.stderr
