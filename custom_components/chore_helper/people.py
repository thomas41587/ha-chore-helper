"""Find the person who completed a chore."""

from __future__ import annotations

from homeassistant.core import HomeAssistant, ServiceCall, callback

from . import const


@callback
def async_get_completed_by(hass: HomeAssistant, call: ServiceCall) -> str | None:
    """Return the given person, or the person linked to the calling user."""
    if completed_by := call.data.get(const.CONF_COMPLETED_BY):
        return completed_by
    if (user_id := call.context.user_id) is None:
        return None
    for person in hass.states.async_all("person"):
        if person.attributes.get("user_id") == user_id:
            return person.entity_id
    return None
