"""Quirk of the Danfoss Ally radiator valve under Zigbee2MQTT.

The Ally takes the temperature of the room in hundredths of a degree on its
external sensor (``external_measured_room_sensor``: ``2100`` for 21 °C), and
forgets it after 35 minutes (Room Sensor Mode) or 3 hours (Auto Offset Mode).
The option "synchronize the device internal temperature" of VTherm writes
degrees, so a room at 21 °C reaches the valve as 0.21 °C.

This quirk writes the room temperature of VTherm scaled by 100 to that entity,
keeps it fresh, and never writes ``-8000``, the value that disables the external
sensor. It never writes the position, the setpoint or the
HVAC mode of the valve.

The synchronization of VTherm must be disabled by the user: the quirk only raises
the repair ``sync_device_internal_temp`` while it is on, and does not pause its
writes, because the two writers would fight.
"""

from __future__ import annotations

import asyncio
import math
from typing import TYPE_CHECKING, ClassVar

from homeassistant.core import Event, callback
from homeassistant.helpers.event import EventStateChangedData, async_call_later, async_track_state_change_event

from ..const import SCOPE_OVER_CLIMATE, STATE_UNAVAILABLE, UNDERLYING_CLIMATE, VT_CONF_SYNC_DEVICE_INTERNAL_TEMP
from ._zigbee_roles import RoleSpec, discover_role_entities, is_z2m
from .base import BaseQuirk, EntityRole, QuirkIssue, to_float

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.device_registry import DeviceEntry

# ---------------------------------------------------------------------------
# Danfoss Ally
#
# Verified = read in the sources of Zigbee2MQTT (zigbee-herdsman-converters
# src/devices/danfoss.ts, and lib/extension/homeassistant.ts of Zigbee2MQTT) and
# in the documentation of the Danfoss Ally. The entity of the external sensor
# has not been checked on a real device.
# ---------------------------------------------------------------------------
# Z2M models: Danfoss Ally, its white label, and the Popp. The Home Assistant
# discovery of Zigbee2MQTT sends the description as ``model`` ("Ally thermostat")
# and the Z2M model as ``model_id`` ("014G2461"), so they are matched on both.
# The Zigbee model ids (eTRV0100...) never reach the Home Assistant registry and are not matched.
ALLY_MODELS = ("014G2461", "014G2463", "701721")  # verified in Z2M

ROLE_EXTERNAL_SENSOR = "external_measured_room_sensor"

_ROLE_SPECS: tuple[RoleSpec, ...] = (
    # Number of the external room temperature, in 0.01 °C. Z2M only: no ZHA name.
    RoleSpec(
        EntityRole(ROLE_EXTERNAL_SENSOR, ("number",)),
        z2m_name="external_measured_room_sensor",  # expose name verified, entity not
    ),
)

# Limits of the value of the converter, in 0.01 °C. -8000 disables the external
# sensor, so the lowest value written is -7999.
MIN_VALUE = -7999
MAX_VALUE = 3500
RESET_VALUE = -8000
# A change of 0.1 °C, in 0.01 °C.
CHANGE_STEP = 10

# 5 minutes: the figure of Danfoss for Room Sensor Mode. The quirk does not read radiator_covered, so
# shortcut: Auto Offset Mode (30 minutes advised) gets it too, upgrade if radiator_covered is read.
MIN_WRITE_INTERVAL = 5 * 60.0
# The valve forgets the value after 35 minutes at the shortest.
REFRESH_INTERVAL = 25 * 60.0


class DanfossAllyQuirk(BaseQuirk):  # pylint: disable=too-many-instance-attributes
    """Writes the room temperature of VTherm to the external sensor of the valve, in 0.01 °C."""

    quirk_id: ClassVar[str] = "danfoss_ally"
    title: ClassVar[str] = "Danfoss Ally (Zigbee2MQTT)"
    underlying_types: ClassVar[frozenset[str]] = frozenset({UNDERLYING_CLIMATE})
    vtherm_scopes: ClassVar[frozenset[str]] = frozenset({SCOPE_OVER_CLIMATE})

    # ------------------------------------------------------------------
    # Discovery and configuration
    # ------------------------------------------------------------------
    @classmethod
    def match_device(cls, device: DeviceEntry) -> bool:
        """True for a Danfoss Ally paired with Zigbee2MQTT.

        Only the model and the model id are compared, as an exact value or as
        ``<description> (<model>)`` (the form of older Zigbee2MQTT versions), ignoring the case. The name ``Ally`` alone
        is a marketing name and does not match.
        """
        if not is_z2m(device):
            return False
        model = (device.model or "").strip().upper()
        model_id = (getattr(device, "model_id", None) or "").strip().upper()
        return any(text == name or text.endswith(f"({name})") for text in (model, model_id) for name in ALLY_MODELS)

    @classmethod
    def discover_entities(cls, hass: HomeAssistant, device: DeviceEntry) -> dict[str, str | None]:
        """Find the number of the external sensor on the device."""
        return discover_role_entities(hass, device, _ROLE_SPECS)

    @classmethod
    def entity_roles(cls) -> list[EntityRole]:
        """Role shown in the config flow."""
        return [spec.role for spec in _ROLE_SPECS]

    # ------------------------------------------------------------------
    # Instance
    # ------------------------------------------------------------------
    def __init__(self, *args) -> None:
        super().__init__(*args)
        # Value last written to the valve, None when nothing was written or the write failed.
        self._last_value: int | None = None
        # A write is due whatever the change: a refresh or a reset found no value to write.
        self._write_due = False
        # Delay of 5 minutes after a write, and a change that waited for its end.
        self._throttled = False
        self._change_waiting = False
        self._throttle_cancel = None
        self._refresh_cancel = None
        # One write at a time: a refresh, a reset or the startup write skips the 5 minutes, so two writes may start
        # together. The lock keeps them in the order they started, so the last value written is the latest.
        self._write_lock = asyncio.Lock()
        # The unavailable valve was already logged as a warning: once per unavailable period.
        self._unavailable_warned = False

    # -- value ---------------------------------------------------------
    def _scaled_temperature(self) -> int | None:
        """Room temperature of VTherm in 0.01 °C, None when nothing may be written.

        None for an unknown temperature and for a value below -7999 (a sensor
        fault: skipped, never clamped). The upper bound is clamped to 3500.
        """
        temperature = getattr(self.runtime, "current_temperature", None)
        if isinstance(temperature, bool):
            return None
        temperature = to_float(temperature)
        if temperature is None or not math.isfinite(temperature):
            return None
        scaled = temperature * 100
        if not math.isfinite(scaled):  # a finite temperature so large that the scaling overflows
            return MAX_VALUE if scaled > 0 else None
        value = round(scaled)
        if value < MIN_VALUE:
            return None
        return min(value, MAX_VALUE)

    def _value_to_write(self) -> int | None:
        """Value to write for a change of the temperature, None when nothing is needed."""
        value = self._scaled_temperature()
        if value is None:
            return None
        if self._write_due or self._last_value is None or abs(value - self._last_value) >= CHANGE_STEP:
            return value
        return None

    # -- writes --------------------------------------------------------
    def _start_write(self, value: int) -> None:
        """Start the 5 minutes and the 25 minutes delays, then write in the background."""
        self._throttled = True
        self._change_waiting = False
        self._cancel_timer("_throttle_cancel")
        self._throttle_cancel = async_call_later(self.hass, MIN_WRITE_INTERVAL, self._on_throttle_end)
        self._arm_refresh()
        self.spawn(self._write(value), "write external temperature")

    async def _write(self, value: int) -> None:
        async with self._write_lock:
            await self._write_locked(value)

    async def _write_locked(self, value: int) -> None:
        entity_id = self.entities.get(ROLE_EXTERNAL_SENSOR)
        if self.superseded or not entity_id:
            return
        # Home Assistant drops an unavailable entity silently in an entity service call (the call
        # succeeds and sends nothing), so nothing may be marked as written: the value and the due
        # flag stay as they are, and the next trigger or the recovery of the valve writes again.
        state = self.hass.states.get(entity_id)
        if state is None or state.state == STATE_UNAVAILABLE:
            if not self._unavailable_warned:
                self._unavailable_warned = True
                self.log.warning("%s is unavailable, the temperature is not written until it is back", entity_id)
            return
        if await self.call_service("number", "set_value", {"entity_id": entity_id, "value": value}):
            self._last_value = value
            self._write_due = False
        else:
            self._last_value = None

    def _cancel_timer(self, name: str) -> None:
        cancel = getattr(self, name)
        if cancel is not None:
            cancel()
            setattr(self, name, None)

    def _arm_refresh(self) -> None:
        self._cancel_timer("_refresh_cancel")
        self._refresh_cancel = async_call_later(self.hass, REFRESH_INTERVAL, self._on_refresh)

    # -- triggers --------------------------------------------------------
    @callback
    def _on_refresh(self, _now) -> None:
        """25 minutes without a write: write the current temperature, when it is known."""
        self._refresh_cancel = None
        self._write_due = True
        self._write_if_possible()

    @callback
    def _on_throttle_end(self, _now) -> None:
        self._throttle_cancel = None
        self._throttled = False
        if self._change_waiting:
            self._change_waiting = False
            self._on_change()

    @callback
    def _write_if_possible(self) -> None:
        """Write now, whatever the 5 minutes delay. Without a value, wait for the next trigger."""
        value = self._scaled_temperature()
        if value is None:
            self.log.debug("room temperature unknown or out of range, nothing written")
            self._arm_refresh()
            return
        self._start_write(value)

    @callback
    def _on_change(self) -> None:
        """The room temperature may have changed: write after 0.1 °C, 5 minutes apart at least."""
        value = self._value_to_write()
        if value is None:
            return
        if self._throttled:
            self._change_waiting = True
            return
        self._start_write(value)

    @callback
    def _on_vtherm_event(self, _event: Event[EventStateChangedData]) -> None:
        self._on_change()

    @callback
    def _on_external_event(self, event: Event[EventStateChangedData]) -> None:
        """The valve reports -8000 (it forgot the value): write the temperature again."""
        new_state = event.data["new_state"]
        old_state = event.data["old_state"]
        if new_state is None or new_state.state == STATE_UNAVAILABLE:
            return
        self._unavailable_warned = False  # the valve is available: a new loss is logged again
        if to_float(new_state.state) != RESET_VALUE:
            if old_state is None or old_state.state == STATE_UNAVAILABLE:
                self._on_change()  # the valve is back: writes a value that was skipped, nothing otherwise
            return
        if old_state is not None and to_float(old_state.state) == RESET_VALUE:
            return
        self.log.info("the valve reports %s, writing the temperature again", RESET_VALUE)
        self._write_due = True
        self._write_if_possible()

    # -- lifecycle -------------------------------------------------------
    async def async_startup(self) -> None:
        """Follow VTherm and the valve, then write a first value."""
        watched = [(self._on_external_event, self.entities.get(ROLE_EXTERNAL_SENSOR))]
        watched.append((self._on_vtherm_event, getattr(self.runtime, "entity_id", None)))
        for listener, entity_id in watched:
            if entity_id:
                self._unsubs.append(async_track_state_change_event(self.hass, [entity_id], listener))
        self._write_due = True
        self._write_if_possible()

    async def async_stop(self) -> None:
        """Stop the timers, then the tasks."""
        self._cancel_timer("_throttle_cancel")
        self._cancel_timer("_refresh_cancel")
        await super().async_stop()

    # -- checks ----------------------------------------------------------
    def check_configuration(self) -> list[QuirkIssue]:
        """Report the synchronization of VTherm: it writes degrees to the same entity."""
        if self.runtime.entry_infos.get(VT_CONF_SYNC_DEVICE_INTERNAL_TEMP):
            return [QuirkIssue("sync_device_internal_temp")]
        return []
