"""Quirk of the Moes BRT-100-TRV radiator valve under Zigbee2MQTT.

The BRT-100-TRV is a Tuya TS0601 valve. Its climate entity has the hvac mode
``heat`` only: there is no ``off``. The preset ``manual`` is needed for the valve
to follow the setpoint, and nothing puts it back when the valve leaves it
(schedule, reset). The ``off`` that VTherm sends is refused, so the valve keeps
heating at its last setpoint. A setpoint can also be lost on the radio without
any error.

This quirk acts through the setpoint and the preset only, never on the position
or the state of the valve (read only in Zigbee2MQTT):

* the preset is kept at ``manual`` in every mode of VTherm, off included;
* when VTherm turns off or goes to sleep, a low setpoint (option
  ``off_setpoint``) is sent before the command of VTherm;
* each setpoint written to the valve, by VTherm or as the off setpoint, is
  checked 30 seconds later and sent again when the valve does not report it,
  three times at most, then reported in the repairs.

A turn of the wheel is not corrected: it is a user action, left to VTherm.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Any, ClassVar

import voluptuous as vol
from homeassistant.core import Event, State, callback
from homeassistant.helpers.event import EventStateChangedData, async_track_state_change_event
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
)

from ..const import SCOPE_OVER_CLIMATE, UNDERLYING_CLIMATE
from ._tuya_preset import TuyaPresetQuirk
from ._zigbee_roles import is_z2m
from .base import QuirkIssue, clamp_temperature, to_float

if TYPE_CHECKING:
    from homeassistant.helpers.device_registry import DeviceEntry

# ---------------------------------------------------------------------------
# Moes BRT-100-TRV
#
# Verified = read in the sources of Zigbee2MQTT, or given by the author of
# issue #14 on his 2 valves. The Zigbee fingerprint (TS0601, _TZE200_b6wax7g0)
# is not used: Home Assistant does not give it for a Zigbee2MQTT device, only
# the model and the model id (see match_device).
# ---------------------------------------------------------------------------
BRT100_MODEL = "BRT-100-TRV"  # verified: model id of the registry, or "(BRT-100-TRV)" in older models

PRESET_MANUAL = "manual"  # verified: the preset needed to follow the setpoint
# VTherm sends sleep as off; both mean "no heating".
OFF_MODES = ("off", "sleep")

# Quirk option
OPT_OFF_SETPOINT = "off_setpoint"
DEFAULT_OFF_SETPOINT = 5.0  # value of the author
# The climate entity goes from 0 to 35 °C in steps of 1; the half degree is allowed.
MIN_ACCEPTED_SETPOINT = 0.0
MAX_ACCEPTED_SETPOINT = 35.0
SETPOINT_STEP = 0.5

# Seconds between a write and the check of the setpoint reported (delay of the
# script of the author), and writes sent again before the repair issue.
SETPOINT_CONFIRM_DELAY = 30.0
MAX_SETPOINT_RESENDS = 3
# Tolerance of the comparison when the climate has no target_temp_step.
DEFAULT_TOLERANCE = 0.25

ISSUE_SETPOINT_NOT_CONFIRMED = "setpoint_not_confirmed"


class MoesBrt100Quirk(TuyaPresetQuirk):  # pylint: disable=too-many-instance-attributes
    """Keeps the BRT-100-TRV in manual, sends an off setpoint, confirms the setpoints."""

    quirk_id: ClassVar[str] = "moes_brt100"
    title: ClassVar[str] = "Moes BRT-100-TRV (Zigbee2MQTT)"
    underlying_types: ClassVar[frozenset[str]] = frozenset({UNDERLYING_CLIMATE})
    vtherm_scopes: ClassVar[frozenset[str]] = frozenset({SCOPE_OVER_CLIMATE})

    # ------------------------------------------------------------------
    # Discovery and configuration
    # ------------------------------------------------------------------
    @classmethod
    def match_device(cls, device: DeviceEntry) -> bool:
        """True for a BRT-100-TRV paired with Zigbee2MQTT.

        Only the model and the model id are used. The description
        "Thermostatic radiator valve" and the manufacturer "Moes" are shared
        with other valves (TV01-ZB, TRV801), and the Zigbee fingerprint is not
        in the registry of a Zigbee2MQTT device.
        """
        if not is_z2m(device):
            return False
        model = (device.model or "").strip().upper()
        model_id = (getattr(device, "model_id", None) or "").strip().upper()
        return any(
            text == BRT100_MODEL or text.endswith(f"({BRT100_MODEL})") for text in (model, model_id)
        )

    @classmethod
    def options_schema(cls) -> vol.Schema:
        """Setpoint sent when VTherm is off."""
        return vol.Schema(
            {
                vol.Required(OPT_OFF_SETPOINT, default=DEFAULT_OFF_SETPOINT): NumberSelector(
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

    # ------------------------------------------------------------------
    # Instance
    # ------------------------------------------------------------------
    def __init__(self, *args: Any) -> None:
        super().__init__(*args)
        # Mode of the last hook, to see a new mode.
        self._previous_mode: str | None = None
        # VTherm went off while the valve was unavailable: the off setpoint waits.
        self._off_unsent = False
        # Setpoint last sent by VTherm that was seen in its state.
        self._last_sent_seen: float | None = None
        # Check of a pending write: the task, the value it expects (None: the
        # setpoint of VTherm) and the resends done.
        self._pending: asyncio.Task | None = None
        self._expected_fixed: float | None = None
        self._resends = 0
        # Repair issue of a setpoint never confirmed, and the value it waits for.
        self._unconfirmed: QuirkIssue | None = None
        self._unconfirmed_expected: float | None = None

    # -- extension points of TuyaPresetQuirk ---------------------------
    def _target_preset(self, mode: str) -> str:
        # Manual in every mode: the valve has no off, and VTherm off keeps manual.
        return PRESET_MANUAL

    # -- setpoint of VTherm --------------------------------------------
    def _vtherm_state(self) -> State | None:
        entity_id = getattr(self.runtime, "entity_id", None)
        return self.hass.states.get(entity_id) if entity_id else None

    def _last_sent(self, state: State | None) -> float | None:
        """Setpoint VTherm last sent to this valve, read in its state.

        It comes from the ``vtherm_over_climate`` attribute of VTherm, an
        internal attribute and not a contract: without it, nothing is confirmed.
        """
        data = None if state is None else state.attributes.get("vtherm_over_climate")
        tracking = data.get("underlying_temperature_tracking") if isinstance(data, dict) else None
        underlyings = tracking.get("underlyings") if isinstance(tracking, dict) else None
        mine = underlyings.get(self.underlying_entity_id) if isinstance(underlyings, dict) else None
        return to_float(mine.get("last_sent_temperature")) if isinstance(mine, dict) else None

    def _expected_setpoint(self) -> float | None:
        """Setpoint the valve must report: the off setpoint, or the one VTherm sent.

        None when VTherm sent none: the target of VTherm is not used, so a wheel
        turn is never corrected.
        """
        if self._expected_fixed is not None:
            return self._expected_fixed
        return self._last_sent(self._vtherm_state())

    def _reported(self, expected: float, state: State | None = None) -> bool:
        """True when the valve reports ``expected``, within half of its step (inclusive)."""
        state = state or self.underlying_state
        if state is None:
            return False
        current = to_float(state.attributes.get("temperature"))
        if current is None:
            return False
        step = to_float(state.attributes.get("target_temp_step"))
        tolerance = step / 2 if step else DEFAULT_TOLERANCE
        return abs(current - expected) <= tolerance + 1e-9

    def _bounded(self, value: float) -> float:
        """Keep a setpoint in the range of the climate entity."""
        state = self.underlying_state
        minimum = to_float(state.attributes.get("min_temp")) if state else None
        maximum = to_float(state.attributes.get("max_temp")) if state else None
        return clamp_temperature(
            value,
            float("-inf") if minimum is None else minimum,
            float("inf") if maximum is None else maximum,
        )

    # -- pending write ---------------------------------------------------
    def _is_pending(self) -> bool:
        return self._pending is not None and not self._pending.done()

    def _end_pending(self) -> None:
        if self._is_pending():
            self._pending.cancel()  # type: ignore[union-attr]
        self._pending = None

    def _clear_unconfirmed(self) -> None:
        if self._unconfirmed is not None:
            self._unconfirmed = None
            self._unconfirmed_expected = None
            self.request_issue_sync()

    def _start_pending(self, fixed: float | None) -> None:
        """A write is pending: check it after the delay. ``fixed`` is the off setpoint."""
        self._end_pending()
        self._clear_unconfirmed()
        self._expected_fixed = fixed
        self._resends = 0
        self._pending = self.spawn(self._confirm(), "confirm setpoint")

    async def _confirm(self) -> None:
        """Check the reported setpoint after each delay, send it again when it differs."""
        while True:
            await self.async_sleep(SETPOINT_CONFIRM_DELAY)
            expected = self._expected_setpoint()
            if expected is None:
                return
            if not self.underlying_available:
                continue
            current = self.underlying_state.attributes.get("temperature")  # type: ignore[union-attr]
            if self._reported(expected):
                return
            if self._resends >= MAX_SETPOINT_RESENDS:
                self.log.warning(
                    "setpoint %s not reported (now %s) after %s resends, resends stopped",
                    expected,
                    current,
                    MAX_SETPOINT_RESENDS,
                )
                self._unconfirmed = QuirkIssue(
                    ISSUE_SETPOINT_NOT_CONFIRMED,
                    placeholders={
                        "setpoint": f"{expected:g}",
                        "current": str(current),
                        "count": str(1 + MAX_SETPOINT_RESENDS),
                    },
                )
                self._unconfirmed_expected = expected
                self.request_issue_sync()
                return
            self._resends += 1
            value = self._bounded(expected)
            self.log.info(
                "setpoint %s not reported (now %s), written again %s/%s",
                value,
                current,
                self._resends,
                MAX_SETPOINT_RESENDS,
            )
            await self._write_setpoint(value, blocking=False)

    async def _write_setpoint(self, value: float, *, blocking: bool) -> None:
        data = {"entity_id": self.underlying_entity_id, "temperature": value}
        await self.call_service("climate", "set_temperature", data, blocking=blocking)

    # -- hook and listeners ----------------------------------------------
    async def async_start(self) -> None:
        """Also follow the state of VTherm, to see the setpoints it sends."""
        if self._started:
            return
        entity_id = getattr(self.runtime, "entity_id", None)
        if entity_id:
            self._last_sent_seen = self._last_sent(self.hass.states.get(entity_id))
            self._unsubs.append(
                async_track_state_change_event(self.hass, [entity_id], self._on_vtherm_event)
            )
        await super().async_start()

    @callback
    def _on_vtherm_event(self, event: Event[EventStateChangedData]) -> None:
        """A new setpoint sent by VTherm is a pending write."""
        sent = self._last_sent(event.data["new_state"])
        if sent is None or sent == self._last_sent_seen:
            return
        self._last_sent_seen = sent
        self.log.debug("VTherm sent the setpoint %s", sent)
        self._start_pending(None)

    async def async_before_underlying_hvac_mode(
        self,
        climate_entity_id: str,
        hvac_mode: str,
        current_hvac_mode: str | None,
        command_cause: str | None,
    ) -> None:
        """Set the preset, then send the off setpoint when VTherm turns off."""
        await super().async_before_underlying_hvac_mode(
            climate_entity_id, hvac_mode, current_hvac_mode, command_cause
        )
        if climate_entity_id != self.underlying_entity_id:
            return
        mode = str(hvac_mode)
        previous, self._previous_mode = self._previous_mode, mode
        if mode in OFF_MODES:
            # The first hook (previous is None) is also the start of HA or a reload
            # with VTherm off: the off setpoint is written then too.
            if previous in OFF_MODES and not self._off_unsent:
                return
            if not self.underlying_available:
                # Written when the valve is back (on_underlying_state).
                self.log.debug("valve unavailable, off setpoint kept for its return")
                self._off_unsent = True
                return
            self._off_unsent = False
            value = self._off_value()
            self.log.info("VTherm %s, off setpoint %s sent", mode, value)
            self._start_pending(value)
            # Written inside the hook: VTherm sends its command when it returns.
            await self._write_setpoint(value, blocking=True)
        else:
            self._off_unsent = False
            if mode != previous:
                # VTherm sends its setpoint again after it heats: confirm that one.
                self._start_pending(None)

    def _off_value(self) -> float:
        return self._bounded(float(self.options.get(OPT_OFF_SETPOINT, DEFAULT_OFF_SETPOINT)))

    async def _send_unsent_off(self) -> None:
        """The valve is back and VTherm is still off: write the off setpoint, once."""
        value = self._off_value()
        self.log.info("valve back, off setpoint %s sent", value)
        self._start_pending(value)
        await self._write_setpoint(value, blocking=False)

    @callback
    def on_underlying_state(self, old_state: State | None, new_state: State) -> None:
        """Correct the preset, and end the check or the repair when the setpoint is reported."""
        super().on_underlying_state(old_state, new_state)
        if self._off_unsent and self.underlying_available:
            # Cleared before the write: its own state change does not write again.
            self._off_unsent = False
            self.spawn(self._send_unsent_off(), "off setpoint after return")
            return
        if self._unconfirmed is not None:
            expected = self._unconfirmed_expected
            if expected is not None and self._reported(expected, new_state):
                self._clear_unconfirmed()
        elif self._is_pending():
            expected = self._expected_setpoint()
            if expected is not None and self._reported(expected, new_state):
                self._end_pending()

    # -- checks --------------------------------------------------------
    def check_configuration(self) -> list[QuirkIssue]:
        """Report a setpoint never confirmed and a valve that keeps leaving its preset."""
        issues = [] if self._unconfirmed is None else [self._unconfirmed]
        issues.extend(super().check_configuration())
        return issues
