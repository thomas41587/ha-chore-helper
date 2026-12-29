"""Custom integration to manage household chores with Home Assistant.

For more details about this integration, please refer to
https://github.com/thomas41587/ha-chore-helper
"""

from __future__ import annotations

from datetime import timedelta

import homeassistant.helpers.config_validation as cv
import homeassistant.util.dt as dt_util
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ENTITY_ID, CONF_TYPE
from homeassistant.core import HomeAssistant, ServiceCall
import voluptuous as vol

from . import calendar_sync, const, events, helpers
from .const import LOGGER
from .create_action import async_register_create_action
from .frontend_card import async_register_card
from .people import async_get_completed_by
from .yaml_config import (
    CONF_CHORES,
    CONFIG_SCHEMA,  # noqa: F401
    async_import_chores,
    async_register_export,
)

PLATFORMS: list[str] = [const.SENSOR_PLATFORM]

MIN_TIME_BETWEEN_UPDATES = timedelta(seconds=30)

COMPLETE_NOW_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_ENTITY_ID): vol.All(cv.ensure_list, [cv.string]),
        vol.Optional(const.ATTR_LAST_COMPLETED): cv.datetime,
        vol.Optional(const.CONF_COMPLETED_BY): cv.entity_domain("person"),
    }
)

UPDATE_STATE_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_ENTITY_ID): vol.All(cv.ensure_list, [cv.string]),
    }
)

ADD_DATE_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_ENTITY_ID): vol.All(cv.ensure_list, [cv.string]),
        vol.Required(const.CONF_DATE): cv.date,
    }
)

REMOVE_DATE_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_ENTITY_ID): vol.All(cv.ensure_list, [cv.string]),
        vol.Optional(const.CONF_DATE): cv.date,
    }
)

ADD_REMOVE_TIME_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_ENTITY_ID): vol.All(cv.ensure_list, [cv.string]),
        vol.Required(const.CONF_TIME): cv.time,
    }
)

OFFSET_DATE_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_ENTITY_ID): vol.All(cv.ensure_list, [cv.string]),
        vol.Optional(const.CONF_DATE): cv.date,
        vol.Required(const.CONF_OFFSET): vol.All(
            vol.Coerce(int), vol.Range(min=-31, max=31)
        ),
    }
)

CLEAR_DATES_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_ENTITY_ID): vol.All(cv.ensure_list, [cv.string]),
        vol.Optional(CONF_TYPE, default=const.CLEAR_DATES_TYPES): vol.All(
            cv.ensure_list, [vol.In(const.CLEAR_DATES_TYPES)]
        ),
    }
)


# pylint: disable=unused-argument
async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Set up platform - register services, initialize data structure."""

    async def handle_add_date(call: ServiceCall) -> None:
        """Handle the add_date service call."""
        entity_ids = call.data.get(CONF_ENTITY_ID, [])
        chore_date = call.data.get(const.CONF_DATE)
        for entity_id in entity_ids:
            LOGGER.debug("called add_date %s from %s", chore_date, entity_id)
            try:
                entity = hass.data[const.DOMAIN][const.SENSOR_PLATFORM][entity_id]
                await entity.add_date(chore_date)
            except KeyError as err:
                LOGGER.error(
                    "Failed adding date %s to %s (%s)",
                    chore_date,
                    entity_id,
                    err,
                )

    async def handle_remove_date(call: ServiceCall) -> None:
        """Handle the remove_date service call."""
        entity_ids = call.data.get(CONF_ENTITY_ID, [])
        chore_date = call.data.get(const.CONF_DATE, None)
        for entity_id in entity_ids:
            LOGGER.debug("called remove_date %s from %s", chore_date, entity_id)
            try:
                entity = hass.data[const.DOMAIN][const.SENSOR_PLATFORM][entity_id]
                await entity.remove_date(chore_date)
            except KeyError as err:
                LOGGER.error(
                    "Failed removing date %s from %s (%s)",
                    chore_date,
                    entity_id,
                    err,
                )

    async def handle_offset_date(call: ServiceCall) -> None:
        """Handle the offset_date service call."""
        entity_ids = call.data.get(CONF_ENTITY_ID, [])
        offset = call.data.get(const.CONF_OFFSET)
        chore_date = call.data.get(const.CONF_DATE, None)
        for entity_id in entity_ids:
            LOGGER.debug(
                "called offset_date %s by %d days for %s",
                chore_date,
                offset,
                entity_id,
            )
            try:
                entity = hass.data[const.DOMAIN][const.SENSOR_PLATFORM][entity_id]
                await entity.offset_date(offset, chore_date)
            except (TypeError, KeyError) as err:
                LOGGER.error("Failed offsetting date for %s - %s", entity_id, err)
                break

    async def handle_clear_dates(call: ServiceCall) -> None:
        """Handle the clear_dates service call."""
        for entity_id in call.data[CONF_ENTITY_ID]:
            LOGGER.debug("called clear_dates for %s", entity_id)
            try:
                entity = hass.data[const.DOMAIN][const.SENSOR_PLATFORM][entity_id]
            except KeyError as err:
                LOGGER.error("Failed clearing dates for %s - %s", entity_id, err)
                continue
            await entity.clear_dates(call.data[CONF_TYPE])

    async def handle_update_state(call: ServiceCall) -> None:
        """Handle the update_state service call."""
        entity_ids = call.data.get(CONF_ENTITY_ID, [])
        for entity_id in entity_ids:
            LOGGER.debug("called update_state for %s", entity_id)
            try:
                entity = hass.data[const.DOMAIN][const.SENSOR_PLATFORM][entity_id]
                await entity.async_refresh_schedule()
            except KeyError as err:
                LOGGER.error("Failed updating state for %s - %s", entity_id, err)

    async def handle_complete_chore(call: ServiceCall) -> None:
        """Handle the complete_chore service call."""
        entity_ids = call.data.get(CONF_ENTITY_ID, [])
        last_completed = call.data.get(const.ATTR_LAST_COMPLETED, helpers.now())
        completed_by = async_get_completed_by(hass, call)
        for entity_id in entity_ids:
            LOGGER.debug("called complete for %s", entity_id)
            try:
                entity = hass.data[const.DOMAIN][const.SENSOR_PLATFORM][entity_id]
                entity.last_completed = dt_util.as_local(last_completed)
                entity.last_completed_by = completed_by
                await entity.async_update_after_completion()
                events.async_fire_completed(entity)
            except KeyError as err:
                LOGGER.error(
                    "Failed setting last completed for %s - %s", entity_id, err
                )

    hass.data.setdefault(const.DOMAIN, {})
    hass.data[const.DOMAIN].setdefault(const.SENSOR_PLATFORM, {})
    await calendar_sync.async_setup(hass)
    hass.services.async_register(
        const.DOMAIN,
        "complete",
        handle_complete_chore,
        schema=COMPLETE_NOW_SCHEMA,
    )
    hass.services.async_register(
        const.DOMAIN,
        "update_state",
        handle_update_state,
        schema=UPDATE_STATE_SCHEMA,
    )
    hass.services.async_register(
        const.DOMAIN, "add_date", handle_add_date, schema=ADD_DATE_SCHEMA
    )
    hass.services.async_register(
        const.DOMAIN,
        "remove_date",
        handle_remove_date,
        schema=REMOVE_DATE_SCHEMA,
    )
    hass.services.async_register(
        const.DOMAIN, "offset_date", handle_offset_date, schema=OFFSET_DATE_SCHEMA
    )
    hass.services.async_register(
        const.DOMAIN, "clear_dates", handle_clear_dates, schema=CLEAR_DATES_SCHEMA
    )
    await async_register_card(hass)
    async_register_create_action(hass)
    async_register_export(hass)
    async_import_chores(hass, config.get(const.DOMAIN, {}).get(CONF_CHORES, []))
    return True


async def async_setup_entry(hass: HomeAssistant, config_entry: ConfigEntry) -> bool:
    """Set up this integration using UI."""
    LOGGER.debug(
        "Setting %s (%s) from ConfigFlow",
        config_entry.title,
        config_entry.options[const.CONF_FREQUENCY],
    )
    config_entry.async_on_unload(config_entry.add_update_listener(update_listener))

    # Add sensor
    await hass.config_entries.async_forward_entry_setups(config_entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, config_entry: ConfigEntry) -> bool:
    """Unload the sensor of a chore.

    The calendar is shared by all chores, so it stays when one of them is unloaded.
    """
    return await hass.config_entries.async_unload_platforms(config_entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, config_entry: ConfigEntry) -> None:
    """Delete what a removed chore wrote to another calendar."""
    calendar_sync.async_remove_chore(hass, config_entry.entry_id)


async def update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload the chore after its options or title changed."""
    hass.config_entries.async_schedule_reload(entry.entry_id)
