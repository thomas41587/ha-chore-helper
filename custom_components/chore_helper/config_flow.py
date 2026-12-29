"""Adds config flow for Chore Helper."""

from __future__ import annotations

# import uuid
from collections.abc import Mapping
from typing import Any, cast

import voluptuous as vol
from homeassistant.config_entries import ConfigFlowResult
from homeassistant.const import ATTR_HIDDEN, CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers import config_validation as cv, selector
from homeassistant.helpers.schema_config_entry_flow import (
    SchemaConfigFlowHandler,
    SchemaFlowError,
    SchemaFlowFormStep,
    SchemaFlowMenuStep,
    SchemaOptionsFlowHandler,
)

from . import calendar_sync, const, helpers


async def _validate_general(
    _: SchemaConfigFlowHandler | SchemaOptionsFlowHandler, data: Any
) -> Any:
    """Store the due time as HH:MM:SS."""
    if const.CONF_DUE_TIME in data:
        data[const.CONF_DUE_TIME] = cv.time(data[const.CONF_DUE_TIME]).isoformat()
    return data


async def _validate_config(
    _: SchemaConfigFlowHandler | SchemaOptionsFlowHandler, data: Any
) -> Any:
    """Validate config."""
    if const.CONF_DAY_OF_MONTH in data and data[const.CONF_DAY_OF_MONTH] < 1:
        data[const.CONF_DAY_OF_MONTH] = None

    if const.CONF_DATE in data:
        if (
            data[const.CONF_DATE] == "0"
            or data[const.CONF_DATE] == "0/0"
            or data[const.CONF_DATE] == ""
        ):
            data[const.CONF_DATE] = None
        else:
            try:
                helpers.month_day_text(data[const.CONF_DATE])
            except vol.Invalid as exc:
                raise SchemaFlowError("month_day") from exc

    if (
        const.CONF_WEEKDAY_ORDER_NUMBER in data
        and int(data[const.CONF_WEEKDAY_ORDER_NUMBER]) == 0
    ):
        data[const.CONF_WEEKDAY_ORDER_NUMBER] = None

    if const.CONF_CHORE_DAY in data and data[const.CONF_CHORE_DAY] == "0":
        data[const.CONF_CHORE_DAY] = None
    return data


def required(
    key: str, options: dict[str, Any], default: Any | None = None
) -> vol.Required:
    """Return vol.Required."""
    if isinstance(options, dict) and key in options:
        suggested_value = options[key]
    elif default is not None:
        suggested_value = default
    else:
        return vol.Required(key)
    return vol.Required(key, description={"suggested_value": suggested_value})


def optional(
    key: str, options: dict[str, Any], default: Any | None = None
) -> vol.Optional:
    """Return vol.Optional."""
    if isinstance(options, dict) and key in options:
        suggested_value = options[key]
    elif default is not None:
        suggested_value = default
    else:
        return vol.Optional(key)
    return vol.Optional(key, description={"suggested_value": suggested_value})


def general_schema_definition(
    handler: SchemaConfigFlowHandler | SchemaOptionsFlowHandler,
) -> Mapping[str, Any]:
    """Create general schema."""
    schema = {
        required(
            const.CONF_FREQUENCY, handler.options, const.DEFAULT_FREQUENCY
        ): selector.SelectSelector(
            selector.SelectSelectorConfig(options=const.FREQUENCY_OPTIONS)
        ),
        optional(
            const.CONF_ICON_NORMAL, handler.options, const.DEFAULT_ICON_NORMAL
        ): selector.IconSelector(),
        optional(
            const.CONF_ICON_TOMORROW, handler.options, const.DEFAULT_ICON_TOMORROW
        ): selector.IconSelector(),
        optional(
            const.CONF_ICON_TODAY, handler.options, const.DEFAULT_ICON_TODAY
        ): selector.IconSelector(),
        optional(
            const.CONF_ICON_OVERDUE, handler.options, const.DEFAULT_ICON_OVERDUE
        ): selector.IconSelector(),
        optional(
            const.CONF_FORECAST_DATES, handler.options, const.DEFAULT_FORECAST_DATES
        ): selector.NumberSelector(
            selector.NumberSelectorConfig(
                min=0,
                max=100,
                mode=selector.NumberSelectorMode.BOX,
                step=1,
            )
        ),
        optional(const.CONF_UPCOMING_DAYS, handler.options): selector.NumberSelector(
            selector.NumberSelectorConfig(
                min=0,
                max=365,
                mode=selector.NumberSelectorMode.BOX,
                step=1,
                unit_of_measurement="day(s)",
            )
        ),
        optional(const.CONF_DUE_TIME, handler.options): selector.TimeSelector(),
        optional(ATTR_HIDDEN, handler.options, False): bool,
        optional(const.CONF_MANUAL, handler.options, False): bool,
        optional(
            const.CONF_SHOW_OVERDUE_TODAY,
            handler.options,
            const.DEFAULT_SHOW_OVERDUE_TODAY,
        ): bool,
        optional(const.CONF_TARGET_CALENDAR, handler.options): selector.EntitySelector(
            selector.EntitySelectorConfig(
                exclude_entities=calendar_sync.async_own_calendars(
                    handler.parent_handler.hass
                ),
                filter=selector.EntityFilterSelectorConfig(
                    domain="calendar",
                    supported_features=["calendar.CalendarEntityFeature.CREATE_EVENT"],
                ),
            )
        ),
        optional(const.CONF_OWNERS, handler.options): selector.EntitySelector(
            selector.EntitySelectorConfig(domain="person", multiple=True)
        ),
        optional(const.CONF_NOTES, handler.options): selector.TextSelector(
            selector.TextSelectorConfig(multiline=True)
        ),
    }

    return schema


async def general_config_schema(
    handler: SchemaConfigFlowHandler | SchemaOptionsFlowHandler,
) -> vol.Schema:
    """Generate config schema."""
    schema_obj = {required(CONF_NAME, handler.options): selector.TextSelector()}
    schema_obj.update(general_schema_definition(handler))
    return vol.Schema(schema_obj)


async def general_options_schema(
    handler: SchemaConfigFlowHandler | SchemaOptionsFlowHandler,
) -> vol.Schema:
    """Generate options schema."""
    return vol.Schema(general_schema_definition(handler))


async def detail_config_schema(
    handler: SchemaConfigFlowHandler | SchemaOptionsFlowHandler,
) -> vol.Schema:
    """Generate options schema."""
    options_schema: dict[vol.Optional | vol.Required, Any] = {}
    frequency = handler.options[const.CONF_FREQUENCY]

    if frequency not in const.BLANK_FREQUENCY:
        if frequency in (
            const.DAILY_FREQUENCY
            + const.WEEKLY_FREQUENCY
            + const.MONTHLY_FREQUENCY
            + const.YEARLY_FREQUENCY
        ):
            uom = {
                "every-n-days": "day(s)",
                "every-n-weeks": "week(s)",
                "every-n-months": "month(s)",
                "every-n-years": "year(s)",
                "after-n-days": "day(s)",
                "after-n-weeks": "week(s)",
                "after-n-months": "month(s)",
                "after-n-years": "year(s)",
            }
            options_schema[required(const.CONF_PERIOD, handler.options)] = (
                selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=1,
                        max=1000,
                        mode=selector.NumberSelectorMode.BOX,
                        unit_of_measurement=uom[frequency],
                    )
                )
            )

        if frequency in const.YEARLY_FREQUENCY:
            options_schema[optional(const.CONF_DATE, handler.options)] = (
                selector.TextSelector()
            )

        if frequency in const.MONTHLY_FREQUENCY:
            options_schema[optional(const.CONF_DAY_OF_MONTH, handler.options)] = (
                selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=0,
                        max=31,
                        mode=selector.NumberSelectorMode.BOX,
                    )
                )
            )

            options_schema[
                optional(const.CONF_WEEKDAY_ORDER_NUMBER, handler.options)
            ] = selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=const.ORDER_OPTIONS,
                    mode=selector.SelectSelectorMode.DROPDOWN,
                )
            )

            options_schema[optional(const.CONF_FORCE_WEEK_NUMBERS, handler.options)] = (
                selector.BooleanSelector()
            )

            options_schema[optional(const.CONF_DUE_DATE_OFFSET, handler.options)] = (
                selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=-7,
                        max=7,
                        mode=selector.NumberSelectorMode.SLIDER,
                        unit_of_measurement="day(s)",
                    )
                )
            )

        if frequency in (const.WEEKLY_FREQUENCY + const.MONTHLY_FREQUENCY):
            options_schema[optional(const.CONF_CHORE_DAY, handler.options)] = (
                selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=const.WEEKDAY_OPTIONS,
                    )
                )
            )

        if frequency in const.WEEKLY_FREQUENCY:
            options_schema[
                required(
                    const.CONF_FIRST_WEEK, handler.options, const.DEFAULT_FIRST_WEEK
                )
            ] = selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=1,
                    max=52,
                    mode=selector.NumberSelectorMode.BOX,
                    unit_of_measurement="weeks",
                )
            )

        if frequency not in const.YEARLY_FREQUENCY:
            options_schema[
                optional(
                    const.CONF_FIRST_MONTH, handler.options, const.DEFAULT_FIRST_MONTH
                )
            ] = selector.SelectSelector(
                selector.SelectSelectorConfig(options=const.MONTH_OPTIONS)
            )
            options_schema[
                optional(
                    const.CONF_LAST_MONTH, handler.options, const.DEFAULT_LAST_MONTH
                )
            ] = selector.SelectSelector(
                selector.SelectSelectorConfig(options=const.MONTH_OPTIONS)
            )

        options_schema[
            required(const.CONF_START_DATE, handler.options, helpers.now().date())
        ] = selector.DateSelector()

    return vol.Schema(options_schema)


async def choose_details_step(_: dict[str, Any]) -> str:
    """Return next step_id for options flow."""
    return "detail"


CONFIG_FLOW: dict[str, SchemaFlowFormStep | SchemaFlowMenuStep] = {
    "user": SchemaFlowFormStep(
        general_config_schema,
        validate_user_input=_validate_general,
        next_step=choose_details_step,
    ),
    "detail": SchemaFlowFormStep(
        detail_config_schema, validate_user_input=_validate_config
    ),
}
OPTIONS_FLOW: dict[str, SchemaFlowFormStep | SchemaFlowMenuStep] = {
    "init": SchemaFlowFormStep(
        general_options_schema,
        validate_user_input=_validate_general,
        next_step=choose_details_step,
    ),
    "detail": SchemaFlowFormStep(
        detail_config_schema, validate_user_input=_validate_config
    ),
}


# mypy: ignore-errors
class ChoreHelperConfigFlowHandler(SchemaConfigFlowHandler, domain=const.DOMAIN):
    """Handle a config or options flow for Chore Helper."""

    config_flow = CONFIG_FLOW
    options_flow = OPTIONS_FLOW
    VERSION = const.CONFIG_VERSION

    async def async_step_import(self, options: dict[str, Any]) -> ConfigFlowResult:
        """Create a chore from options that were already validated."""
        options = dict(options)
        yaml = options.pop(const.CONF_YAML, None)
        if yaml is None:
            return self.async_create_entry(data=options)

        await self.async_set_unique_id(yaml["unique_id"])
        self._abort_if_unique_id_configured()
        result = self.async_create_entry(data=options)
        # The schema flow has no parameter for data.
        result["data"] = {const.CONF_YAML: yaml["source"]}
        return result

    @callback
    def async_config_entry_title(self, options: Mapping[str, Any]) -> str:
        """Return config entry title.

        The options parameter contains config entry options, which is the union of user
        input from the config flow steps.
        """
        return cast(str, options["name"]) if "name" in options else ""
