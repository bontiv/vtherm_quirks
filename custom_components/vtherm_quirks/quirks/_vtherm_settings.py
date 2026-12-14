"""Settings of Versatile Thermostat that the quirks read to raise repairs.

The name starts with ``_``: the registry does not look for quirks in this module.
"""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

# "Follow underlying changes": in older VTherm cores, a key of the attribute
# vtherm_over_climate of the thermostat; since its extraction, the switch of the
# plugin Follow Device Changes, unique id "<VTherm unique id>_follow_device_changes".
ATTR_OVER_CLIMATE = "vtherm_over_climate"
ATTR_FOLLOW_UNDERLYING = "follow_underlying_temp_change"
FOLLOW_DEVICE_CHANGES_DOMAIN = "vtherm_follow_device_changes"
FOLLOW_DEVICE_CHANGES_SUFFIX = "follow_device_changes"


def follow_underlying_setting(hass: HomeAssistant, runtime: Any) -> str | None:
    """Name of the "follow underlying changes" setting when it is on, else None.

    The name is the attribute key for an older core, the entity id of the switch
    for the plugin Follow Device Changes.
    """
    entity_id = getattr(runtime, "entity_id", None)
    state = hass.states.get(entity_id) if entity_id else None
    data = None if state is None else state.attributes.get(ATTR_OVER_CLIMATE)
    if isinstance(data, dict) and data.get(ATTR_FOLLOW_UNDERLYING) is True:
        return ATTR_FOLLOW_UNDERLYING
    unique_id = getattr(runtime, "unique_id", None)
    if not unique_id:
        return None
    switch = er.async_get(hass).async_get_entity_id(
        "switch", FOLLOW_DEVICE_CHANGES_DOMAIN, f"{unique_id}_{FOLLOW_DEVICE_CHANGES_SUFFIX}"
    )
    switch_state = hass.states.get(switch) if switch else None
    if switch_state is not None and switch_state.state == "on":
        return switch
    return None
