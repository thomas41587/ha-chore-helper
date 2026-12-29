"""The create action, which adds a chore without the UI.

Every user may call it, also users who are not administrators. For that reason it
can only add chores: changing and deleting them stays with the administrators.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

import homeassistant.helpers.config_validation as cv
import voluptuous as vol
from homeassistant.const import ATTR_HIDDEN, CONF_ENTITY_ID, CONF_NAME, WEEKDAYS
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er

from . import const, helpers
from .create import async_create_chore

SERVICE_CREATE = "create"
CONF_ICON = "icon"

# Fields that only some frequencies use
FREQUENCY_FIELDS = {
    const.CONF_CHORE_DAY: const.WEEKLY_FREQUENCY + const.MONTHLY_FREQUENCY,
    const.CONF_DAY_OF_MONTH: const.MONTHLY_FREQUENCY,
    const.CONF_DATE: const.YEARLY_FREQUENCY,
}


def _drop_empty(data: dict[str, Any]) -> dict[str, Any]:
    """Treat empty fields as missing, so that scripts can pass on empty inputs."""
    return {
        key: value for key, value in data.items() if value not in (None, "", [], {})
    }


def _whole_number(value: float) -> float:
    """Refuse fractions, but keep the float that the number selector stores."""
    if not value.is_integer():
        raise vol.Invalid("expected a whole number")
    return value


def _number(minimum: int, maximum: int) -> vol.All:
    """Validate a whole number in a range."""
    return vol.All(
        vol.Coerce(float), vol.Range(min=minimum, max=maximum), _whole_number
    )


def _date_text(value: Any) -> str:
    """Validate a date and return it as the date selector stores it."""
    day = cv.date(value)
    return (day.date() if isinstance(day, datetime) else day).isoformat()


def _time_text(value: Any) -> str:
    """Validate a time and return it as the time selector stores it."""
    return cv.time(value).isoformat()


def _check_frequency(data: dict[str, Any]) -> dict[str, Any]:
    """Refuse fields that the chosen frequency does not use."""
    frequency = data[const.CONF_FREQUENCY]
    for key, frequencies in FREQUENCY_FIELDS.items():
        if key in data and frequency not in frequencies:
            raise vol.Invalid(f"not used with frequency {frequency}", path=[key])
    return data


CREATE_SCHEMA = vol.Schema(
    vol.All(
        _drop_empty,
        vol.Schema(
            {
                vol.Required(CONF_NAME): vol.All(
                    cv.string, vol.Strip, vol.Length(min=1, max=255)
                ),
                vol.Optional(
                    const.CONF_FREQUENCY, default=const.DEFAULT_FREQUENCY
                ): vol.In([option["value"] for option in const.FREQUENCY_OPTIONS]),
                vol.Optional(const.CONF_PERIOD, default=const.DEFAULT_PERIOD): _number(
                    1, 1000
                ),
                vol.Optional(const.CONF_START_DATE): _date_text,
                vol.Optional(const.CONF_CHORE_DAY): vol.In(WEEKDAYS),
                vol.Optional(const.CONF_DAY_OF_MONTH): _number(1, 31),
                vol.Optional(const.CONF_DATE): vol.All(
                    cv.string, helpers.month_day_text
                ),
                vol.Optional(CONF_ICON): cv.icon,
                vol.Optional(const.CONF_DUE_TIME): _time_text,
                vol.Optional(const.CONF_NOTES): cv.string,
                vol.Optional(const.CONF_OWNERS): cv.entities_domain("person"),
                vol.Optional(const.CONF_UPCOMING_DAYS): _number(0, 365),
            }
        ),
        _check_frequency,
    )
)


def _to_options(data: dict[str, Any]) -> dict[str, Any]:
    """Return the options that the UI stores for the same input."""
    data = dict(data)
    frequency = data[const.CONF_FREQUENCY]
    options = {
        const.CONF_ICON_NORMAL: data.pop(CONF_ICON, const.DEFAULT_ICON_NORMAL),
        const.CONF_ICON_TOMORROW: const.DEFAULT_ICON_TOMORROW,
        const.CONF_ICON_TODAY: const.DEFAULT_ICON_TODAY,
        const.CONF_ICON_OVERDUE: const.DEFAULT_ICON_OVERDUE,
        const.CONF_FORECAST_DATES: float(const.DEFAULT_FORECAST_DATES),
        ATTR_HIDDEN: False,
        const.CONF_MANUAL: False,
        const.CONF_SHOW_OVERDUE_TODAY: const.DEFAULT_SHOW_OVERDUE_TODAY,
    }
    if frequency in const.BLANK_FREQUENCY:
        # A manual chore has no schedule
        data.pop(const.CONF_PERIOD, None)
        data.pop(const.CONF_START_DATE, None)
        return options | data

    options[const.CONF_START_DATE] = helpers.now().date().isoformat()
    if frequency in const.WEEKLY_FREQUENCY:
        options[const.CONF_FIRST_WEEK] = float(const.DEFAULT_FIRST_WEEK)
    if frequency not in const.YEARLY_FREQUENCY:
        options[const.CONF_FIRST_MONTH] = const.DEFAULT_FIRST_MONTH
        options[const.CONF_LAST_MONTH] = const.DEFAULT_LAST_MONTH
    return options | data


async def _async_handle_create(call: ServiceCall) -> ServiceResponse:
    """Create a chore and return its entity ID."""
    entry = await async_create_chore(call.hass, _to_options(call.data))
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
