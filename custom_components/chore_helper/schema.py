"""Validation of the options of one chore, for YAML and actions."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import homeassistant.helpers.config_validation as cv
import voluptuous as vol
from homeassistant.const import ATTR_HIDDEN, CONF_NAME

from . import const, helpers

ICON_KEYS = (
    const.CONF_ICON_NORMAL,
    const.CONF_ICON_TOMORROW,
    const.CONF_ICON_TODAY,
    const.CONF_ICON_OVERDUE,
)

_PERIODIC = (const.CONF_PERIOD, const.CONF_START_DATE)
_MONTHS = (const.CONF_FIRST_MONTH, const.CONF_LAST_MONTH)
_FREQUENCY_KEYS: dict[str, tuple[str, ...]] = {
    **dict.fromkeys(const.DAILY_FREQUENCY, (*_PERIODIC, *_MONTHS)),
    **dict.fromkeys(
        const.WEEKLY_FREQUENCY,
        (*_PERIODIC, *_MONTHS, const.CONF_CHORE_DAY, const.CONF_FIRST_WEEK),
    ),
    **dict.fromkeys(
        const.MONTHLY_FREQUENCY,
        (
            *_PERIODIC,
            *_MONTHS,
            const.CONF_CHORE_DAY,
            const.CONF_DAY_OF_MONTH,
            const.CONF_WEEKDAY_ORDER_NUMBER,
            const.CONF_FORCE_WEEK_NUMBERS,
            const.CONF_DUE_DATE_OFFSET,
        ),
    ),
    **dict.fromkeys(const.YEARLY_FREQUENCY, (*_PERIODIC, const.CONF_DATE)),
    **dict.fromkeys(const.BLANK_FREQUENCY, ()),
}
_ALL_FREQUENCY_KEYS = {key for keys in _FREQUENCY_KEYS.values() for key in keys}


def key_applies(key: str, frequency: str) -> bool:
    """Return if chores with this frequency use the option."""
    return key not in _ALL_FREQUENCY_KEYS or key in _FREQUENCY_KEYS.get(frequency, ())


def _name(value: Any) -> str:
    if not (name := cv.string(value).strip()):
        raise vol.Invalid("must not be empty")
    return name


def _whole_number(minimum: int, maximum: int) -> Callable[[Any], float]:
    """Validate a whole number and return a float, like the number fields in the UI."""

    def validate(value: Any) -> float:
        try:
            number = float(value)
        except (TypeError, ValueError):
            number = None
        if (
            number is None
            or not number.is_integer()
            or not minimum <= number <= maximum
        ):
            raise vol.Invalid(f"must be a whole number from {minimum} to {maximum}")
        return number

    return validate


def _select(options: list[Any]) -> vol.All:
    return vol.All(cv.string, vol.In([option["value"] for option in options]))


def _date_text(value: Any) -> str:
    return cv.date(value).strftime("%Y-%m-%d")


def _month_day(value: Any) -> str:
    try:
        return helpers.month_day_text(cv.string(value))
    except vol.Invalid as err:
        raise vol.Invalid("must be a date in the form mm/dd, like 05/31") from err


def _time_text(value: Any) -> str:
    # YAML reads 18:30:00 without quotes as a number.
    try:
        return cv.time(value).strftime("%H:%M:%S")
    except vol.Invalid as err:
        raise vol.Invalid("must be a time in quotes, like '18:30:00'") from err


def _finish_chore(chore: dict[str, Any]) -> dict[str, Any]:
    """Check the options against each other and add the defaults of the UI."""
    frequency = chore[const.CONF_FREQUENCY]
    for key in chore:
        if not key_applies(key, frequency):
            raise vol.Invalid(
                f"'{key}' cannot be used with frequency '{frequency}'", path=[key]
            )

    # "0" is "None" in the UI, and an empty icon means no icon.
    options = {
        key: value
        for key, value in chore.items()
        if value is not None
        and not (key == const.CONF_DAY_OF_MONTH and value == 0)
        and not (
            key in (const.CONF_CHORE_DAY, const.CONF_WEEKDAY_ORDER_NUMBER)
            and value == "0"
        )
    }

    if frequency not in const.BLANK_FREQUENCY and const.CONF_PERIOD not in options:
        raise vol.Invalid(
            f"'{const.CONF_PERIOD}' is required with frequency '{frequency}'",
            path=[const.CONF_PERIOD],
        )
    if const.CONF_CHORE_DAY in options:
        if const.CONF_DAY_OF_MONTH in options:
            raise vol.Invalid(
                f"use either '{const.CONF_CHORE_DAY}' or '{const.CONF_DAY_OF_MONTH}'",
                path=[const.CONF_DAY_OF_MONTH],
            )
    else:
        for key in (const.CONF_WEEKDAY_ORDER_NUMBER, const.CONF_FORCE_WEEK_NUMBERS):
            if options.get(key):
                raise vol.Invalid(f"'{key}' needs '{const.CONF_CHORE_DAY}'", path=[key])

    for key, default in (
        (const.CONF_FIRST_WEEK, float(const.DEFAULT_FIRST_WEEK)),
        (const.CONF_FIRST_MONTH, const.DEFAULT_FIRST_MONTH),
        (const.CONF_LAST_MONTH, const.DEFAULT_LAST_MONTH),
        (const.CONF_START_DATE, _date_text(helpers.now().date())),
    ):
        if key_applies(key, frequency):
            options.setdefault(key, default)

    # YAML text is a subclass of str that remembers its line. Store plain text.
    return {
        str(key): str(value) if isinstance(value, str) else value
        for key, value in options.items()
    }


def _icon(value: Any) -> str | None:
    return None if value is None else cv.icon(value)


# All options in the order in which they are exported.
_FIELDS = vol.Schema(
    {
        vol.Required(CONF_NAME): _name,
        vol.Required(const.CONF_FREQUENCY): _select(const.FREQUENCY_OPTIONS),
        vol.Optional(const.CONF_PERIOD): _whole_number(1, 1000),
        vol.Optional(const.CONF_CHORE_DAY): _select(const.WEEKDAY_OPTIONS),
        vol.Optional(const.CONF_DAY_OF_MONTH): _whole_number(0, 31),
        vol.Optional(const.CONF_WEEKDAY_ORDER_NUMBER): _select(const.ORDER_OPTIONS),
        vol.Optional(const.CONF_FORCE_WEEK_NUMBERS): cv.boolean,
        vol.Optional(const.CONF_DUE_DATE_OFFSET): _whole_number(-7, 7),
        vol.Optional(const.CONF_DATE): _month_day,
        vol.Optional(const.CONF_START_DATE): _date_text,
        vol.Optional(const.CONF_FIRST_WEEK): _whole_number(1, 52),
        vol.Optional(const.CONF_FIRST_MONTH): _select(const.MONTH_OPTIONS),
        vol.Optional(const.CONF_LAST_MONTH): _select(const.MONTH_OPTIONS),
        vol.Optional(const.CONF_DUE_TIME): _time_text,
        vol.Optional(const.CONF_NOTES): cv.string,
        vol.Optional(const.CONF_OWNERS): vol.All(
            cv.entities_domain("person"),
            lambda owners: [str(owner) for owner in owners],
        ),
        vol.Optional(const.CONF_UPCOMING_DAYS): _whole_number(0, 365),
        vol.Optional(const.CONF_TARGET_CALENDAR): cv.entity_domain("calendar"),
        vol.Optional(
            const.CONF_FORECAST_DATES, default=const.DEFAULT_FORECAST_DATES
        ): _whole_number(0, 100),
        vol.Optional(ATTR_HIDDEN, default=False): cv.boolean,
        vol.Optional(const.CONF_MANUAL, default=False): cv.boolean,
        vol.Optional(
            const.CONF_SHOW_OVERDUE_TODAY, default=const.DEFAULT_SHOW_OVERDUE_TODAY
        ): cv.boolean,
        vol.Optional(const.CONF_ICON_NORMAL, default=const.DEFAULT_ICON_NORMAL): _icon,
        vol.Optional(
            const.CONF_ICON_TOMORROW, default=const.DEFAULT_ICON_TOMORROW
        ): _icon,
        vol.Optional(const.CONF_ICON_TODAY, default=const.DEFAULT_ICON_TODAY): _icon,
        vol.Optional(
            const.CONF_ICON_OVERDUE, default=const.DEFAULT_ICON_OVERDUE
        ): _icon,
    }
)
OPTION_KEYS: tuple[str, ...] = tuple(str(key) for key in _FIELDS.schema)

# Returns the options of one chore exactly as the UI stores them.
CHORE_SCHEMA = vol.Schema(vol.All(_FIELDS, _finish_chore))
