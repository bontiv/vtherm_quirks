"""Quirk of the Honeywell Evohome zones provided by RAMSES CC.

An Evohome valve (for example the HR92) switches to the HVAC mode ``off`` when
it receives its 5 °C frost-protection setpoint. When VTherm regulates such a
zone and computes 5 °C, the zone reports ``off``, VTherm asks for ``heat``,
RAMSES CC sends its wake-up setpoint, VTherm sends 5 °C again, and the loop
repeats.

This quirk keeps the regulated temperature sent to the zone at or above a
minimum. It only raises the temperature VTherm sends: the target of VTherm, the
HVAC mode of the zone and an explicit ``off`` are left alone.
"""
from __future__ import annotations

import math
from typing import TYPE_CHECKING, ClassVar

import voluptuous as vol
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
)

from ..const import HVAC_OFF, SCOPE_OVER_CLIMATE, UNDERLYING_CLIMATE
from .base import BaseQuirk, to_float

if TYPE_CHECKING:
    from homeassistant.helpers.device_registry import DeviceEntry

# Domain of the RAMSES CC integration: its devices are identified by
# ``("ramses_cc", "<ramses device id>")``. Read in the sources of RAMSES CC
# (entity.py); not checked on a real installation.
RAMSES_CC_DOMAIN = "ramses_cc"

OPT_MIN_SETPOINT = "min_setpoint"
DEFAULT_MIN_SETPOINT = 6.0
# Lowest value that leaves the frost-protection state, as reported in the
# issue of the plugin. Unverified on hardware.
MIN_ACCEPTED_SETPOINT = 5.5
MAX_ACCEPTED_SETPOINT = 30.0
SETPOINT_STEP = 0.5

# Absorbs the float error of a division such as 5.5 / 0.1.
_STEP_EPSILON = 1e-9


class HoneywellEvohomeQuirk(BaseQuirk):
    """Keeps the temperature sent to an Evohome zone above its frost-protection value."""

    quirk_id: ClassVar[str] = "honeywell_evohome"
    title: ClassVar[str] = "Honeywell Evohome (RAMSES CC)"
    underlying_types: ClassVar[frozenset[str]] = frozenset({UNDERLYING_CLIMATE})
    vtherm_scopes: ClassVar[frozenset[str]] = frozenset({SCOPE_OVER_CLIMATE})

    @classmethod
    def match_device(cls, device: DeviceEntry) -> bool:
        """True for a device of the RAMSES CC integration."""
        return any(identifier[0] == RAMSES_CC_DOMAIN for identifier in device.identifiers)

    @classmethod
    def options_schema(cls) -> vol.Schema:
        """Minimum temperature sent to the zone."""
        return vol.Schema(
            {
                vol.Required(OPT_MIN_SETPOINT, default=DEFAULT_MIN_SETPOINT): NumberSelector(
                    NumberSelectorConfig(
                        min=MIN_ACCEPTED_SETPOINT,
                        max=MAX_ACCEPTED_SETPOINT,
                        step=SETPOINT_STEP,
                        unit_of_measurement="°C",
                        mode=NumberSelectorMode.BOX,
                    )
                ),
            }
        )

    def _floor(self, regulation_step: float) -> float:
        """Minimum to send, already compatible with the step the core rounds to.

        The core rounds the adjusted value to ``regulation_step`` afterwards. A
        minimum that is not a multiple of the step (5.5 with a step of 1) could
        be rounded under itself, so it is raised to the next multiple.
        """
        floor = float(self.options[OPT_MIN_SETPOINT])
        if regulation_step > 0:
            floor = round(
                math.ceil(floor / regulation_step - _STEP_EPSILON) * regulation_step, 6
            )
        # A minimum above what the zone accepts would be refused by the zone.
        state = self.underlying_state
        max_temp = to_float(state.attributes.get("max_temp")) if state else None
        if max_temp is not None:
            floor = min(floor, max_temp)
        return floor

    def adjust_regulated_temperature(
        self,
        desired: float,
        regulation_step: float,
        command_cause: str | None,
    ) -> float | None:
        """Raise the regulated temperature to the minimum, unless VTherm is off."""
        if self.runtime.vtherm_hvac_mode == HVAC_OFF:
            return None
        floor = self._floor(regulation_step)
        if desired >= floor:
            return None
        self.log.debug(
            "regulated temperature %s raised to the minimum %s", desired, floor
        )
        return floor
