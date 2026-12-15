"""Quirk of the Eurotronic Spirit Zigbee (SPZB0001) and Comet Zigbee (COZB0001) under Zigbee2MQTT.

Both models share one Zigbee2MQTT converter, so one quirk covers them. The module is
named after the brand and the device type; the id keeps the name of the first model (see ``quirk_id``).

The Spirit and the Comet only follow ``valve_position`` when their ``trv_mode``
is ``1``. In mode ``2`` (the default) they regulate on their own setpoint and
ignore the position. Zigbee2MQTT does not configure the reporting of these two
attributes: their state in Home Assistant is what was last written, so a
device back in mode 2 by itself stays invisible.

This quirk keeps ``trv_mode`` on ``1`` when VTherm drives the valve directly
and on ``2`` otherwise. It writes it at startup, when the thermostat leaves
OFF (the device may have rebooted meanwhile), after the valve commands of
VTherm and when the select changes. After a switch to ``1`` it writes the last
opening of VTherm again.

For an ``over_valve`` thermostat the underlying is the ``valve_position``
number itself: the mode is always ``1``, VTherm sends no hook, and the opening
written again after a switch to ``1`` is the current state of that number.

For an ``over_climate`` thermostat the quirk writes no mode while VTherm is
``off`` (or its state is not known yet). When VTherm leaves OFF, the mode is
written at the first valve command that follows, which VTherm sends after the
hvac_mode: so the device takes ``heat`` first, then ``trv_mode``. The Comet couples ``system_mode`` and ``trv_mode`` (observed on one
device): ``heat`` and ``off`` set ``trv_mode`` to 2, ``trv_mode`` 1 sets
``system_mode`` to ``auto``. So about 5 seconds after a ``heat`` command of
VTherm (not ``off``, not a command that carries a cause) the quirk writes
``trv_mode`` 1 again, outside the limit of corrections but with its own
budget, and it stops when VTherm keeps sending the same mode while the device
shows ``auto`` (a loop with ``repair_incorrect_state`` or another sender).

ZHA does not expose ``trv_mode`` nor ``valve_position``: it is not covered.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, ClassVar

from homeassistant.core import Event, HomeAssistant, State, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import (
    EventStateChangedData,
    async_track_state_change_event,
)

from ..const import (
    CAUSE_RECALIBRATION,
    CAUSE_REPAIR,
    CAUSE_STARTUP,
    HVAC_AUTO,
    HVAC_OFF,
    SCOPE_OVER_CLIMATE,
    SCOPE_OVER_VALVE,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
    UNDERLYING_CLIMATE,
    UNDERLYING_VALVE,
    VT_AUTO_REGULATION_VALVE,
    VT_CONF_AUTO_REGULATION_MODE,
    VT_CONF_CLOSING_DEGREE_LIST,
    VT_CONF_OPENING_DEGREE_LIST,
    VT_CONF_REPAIR_INCORRECT_STATE,
    VT_CONF_THERMOSTAT_TYPE,
    VT_THERMOSTAT_VALVE,
)
from ._zigbee_roles import RoleSpec, discover_role_entities, is_z2m
from .base import BaseQuirk, EntityRole, QuirkIssue, get_device_of_entity, to_float

if TYPE_CHECKING:
    import asyncio

    from homeassistant.helpers.device_registry import DeviceEntry
    from vtherm_api import ValveCommand

# ---------------------------------------------------------------------------
# Eurotronic Spirit Zigbee
#
# Verified = read in the sources of Zigbee2MQTT (zigbee-herdsman-converters
# src/devices/eurotronic.ts).
# ---------------------------------------------------------------------------
EUROTRONIC_MANUFACTURER = "EUROTRONIC"  # verified
SPZB0001_MODEL = "SPZB0001"  # verified: Z2M model id, or "(SPZB0001)" in older models
# verified: Z2M model of the Comet, shown as model_id in Home Assistant. The converter
# fingerprints it by the Zigbee model id SPZB0001 and a list of date codes.
COZB0001_MODEL = "COZB0001"
SUPPORTED_MODELS = (SPZB0001_MODEL, COZB0001_MODEL)

TRV_MODE_VALVE = "1"  # verified: the valve follows valve_position
TRV_MODE_AUTO = "2"  # verified: internal regulation (default)

ROLE_TRV_MODE = "trv_mode"
ROLE_VALVE_POSITION = "valve_position"

# A mode already written is not written again before this delay (seconds).
RESEND_DELAY = 10.0
# Corrections before the repair issue, in a sliding window (seconds).
MAX_CORRECTIONS = 3
CORRECTION_WINDOW = 3600.0
# Maximum of a percent scale: an opening entity with a higher max is not in percent.
PERCENT_MAX = 100.0

# Writes after a hvac_mode command of VTherm (over_climate with direct valve control).
# shortcut: guessed values, to confirm with the real test of the reporter (issue #12).
# Delay after the command before writing trv_mode 1 again (seconds).
COMMAND_SETTLE_DELAY = 5.0
# A reported trv_mode is neither counted nor corrected this long after a command (seconds).
COMMAND_WINDOW = 30.0
# Budget of the writes after a command: a gap of at least COMMAND_GAP seconds
# (compared strictly), and at most MAX_COMMAND_WRITES in COMMAND_WRITES_WINDOW.
COMMAND_GAP = 60.0
MAX_COMMAND_WRITES = 10
COMMAND_WRITES_WINDOW = 3600.0
# Loop signature: a command that repeats the last hvac_mode while the device shows
# auto. At the SIGNATURE_MAX-th in SIGNATURE_WINDOW seconds the quirk stops.
SIGNATURE_MAX = 3
SIGNATURE_WINDOW = 6 * 3600.0

# "Follow underlying changes": in older VTherm cores, a key of the attribute
# vtherm_over_climate of the thermostat; since its extraction, the switch of the
# plugin Follow Device Changes, unique id "<VTherm unique id>_follow_device_changes".
ATTR_OVER_CLIMATE = "vtherm_over_climate"
ATTR_FOLLOW_UNDERLYING = "follow_underlying_temp_change"
FOLLOW_DEVICE_CHANGES_DOMAIN = "vtherm_follow_device_changes"
FOLLOW_DEVICE_CHANGES_SUFFIX = "follow_device_changes"

ISSUE_TRV_MODE_KEEPS_CHANGING = "trv_mode_keeps_changing"
ISSUE_VALVE_SCALE_PERCENT = "valve_scale_percent"
ISSUE_CLOSING_NOT_SUPPORTED = "closing_entity_not_supported"
ISSUE_COMET_LOOP_SETTINGS = "comet_loop_settings"

_ROLE_SPECS: tuple[RoleSpec, ...] = (
    RoleSpec(EntityRole(ROLE_TRV_MODE, ("select",)), z2m_name="trv_mode"),
    RoleSpec(
        EntityRole(ROLE_VALVE_POSITION, ("number",), required=False),
        z2m_name="valve_position",
    ),
)


class EurotronicTrvQuirk(BaseQuirk):  # pylint: disable=too-many-instance-attributes  # the counters of each guard
    """Keeps the trv_mode of the Spirit and Comet Zigbee in line with the valve control of VTherm."""

    # Not renamed with the module: the id is stored in the config entries and is the key of the translations. It keeps the name of the first model.
    quirk_id: ClassVar[str] = "eurotronic_spzb0001"
    title: ClassVar[str] = "Eurotronic Spirit Zigbee SPZB0001 / Comet Zigbee COZB0001 (Zigbee2MQTT)"
    underlying_types: ClassVar[frozenset[str]] = frozenset({UNDERLYING_CLIMATE, UNDERLYING_VALVE})
    vtherm_scopes: ClassVar[frozenset[str]] = frozenset({SCOPE_OVER_CLIMATE, SCOPE_OVER_VALVE})

    # ------------------------------------------------------------------
    # Discovery and configuration
    # ------------------------------------------------------------------
    @classmethod
    def match_device(cls, device: DeviceEntry) -> bool:
        """True for an Eurotronic SPZB0001 or COZB0001 paired with Zigbee2MQTT."""
        if (device.manufacturer or "").strip().upper() != EUROTRONIC_MANUFACTURER:
            return False
        if not is_z2m(device):
            return False
        model = (device.model or "").upper()
        model_id = (getattr(device, "model_id", None) or "").upper()
        return any(name in model or name in model_id for name in SUPPORTED_MODELS)

    @classmethod
    def discover_entities(
        cls, hass: HomeAssistant, device: DeviceEntry
    ) -> dict[str, str | None]:
        return discover_role_entities(hass, device, _ROLE_SPECS)

    @classmethod
    def entity_roles(cls) -> list[EntityRole]:
        return [spec.role for spec in _ROLE_SPECS]

    # ------------------------------------------------------------------
    # Instance
    # ------------------------------------------------------------------
    def __init__(self, *args: Any) -> None:
        super().__init__(*args)
        self._last_opening: int | None = None
        # Highest opening seen in a command of VTherm (scale check fallback).
        self._max_commanded: int | None = None
        # Last mode written and when.
        self._sent_mode: str | None = None
        self._sent_at: float | None = None
        self._corrections: list[float] = []
        self._stuck: QuirkIssue | None = None
        # hvac_mode commands of VTherm (over_climate with direct valve control).
        self._hvac_command_at: float | None = None
        self._command_task: asyncio.Task | None = None
        self._command_writes: list[float] = []
        self._last_sent_mode: str | None = None
        self._signatures: list[float] = []
        # VTherm left OFF: the mode is written at the next valve command.
        self._write_at_valve_command = False

    # -- helpers -------------------------------------------------------
    def _now(self) -> float:
        return self.hass.loop.time()

    def _entity(self, role: str) -> str | None:
        return self.entities.get(role) or None

    def _state(self, entity_id: str | None) -> State | None:
        return self.hass.states.get(entity_id) if entity_id else None

    def _over_valve(self) -> bool:
        """True when the thermostat is over_valve: its underlying is valve_position."""
        return self.runtime.entry_infos.get(VT_CONF_THERMOSTAT_TYPE) == VT_THERMOSTAT_VALVE

    def _wanted_mode(self) -> str:
        """trv_mode 1 with the direct valve control of VTherm or over_valve, 2 otherwise."""
        if self._over_valve():
            return TRV_MODE_VALVE
        regulation = self.runtime.entry_infos.get(VT_CONF_AUTO_REGULATION_MODE)
        return TRV_MODE_VALVE if regulation == VT_AUTO_REGULATION_VALVE else TRV_MODE_AUTO

    def _vtherm_off(self) -> bool:
        """True when VTherm is off or its state is not known yet."""
        state = self._state(getattr(self.runtime, "entity_id", None))
        return state is None or state.state in (HVAC_OFF, STATE_UNAVAILABLE, STATE_UNKNOWN)

    def _held_while_off(self, vtherm_mode: str | None = None) -> bool:
        """over_climate: no trv_mode written while VTherm is off (or not known yet).

        ``vtherm_mode`` is the mode given by the hook, when there is one: the state
        of the VTherm entity is written only at the end of its cycle. Writing
        trv_mode 1 sets a Comet to auto. over_valve is not concerned: VTherm sends
        no hvac_mode to the device and no hook when it leaves OFF.
        """
        if self._over_valve():
            return False
        if vtherm_mode is not None:
            return vtherm_mode == HVAC_OFF
        return self._vtherm_off()

    def _is_comet(self) -> bool:
        """True when the underlying belongs to a Comet COZB0001."""
        device = get_device_of_entity(self.hass, self.underlying_entity_id)
        if device is None:
            return False
        model = (device.model or "").upper()
        model_id = (getattr(device, "model_id", None) or "").upper()
        return COZB0001_MODEL in model or COZB0001_MODEL in model_id

    def _in_command_window(self) -> bool:
        return (
            self._hvac_command_at is not None
            and self._now() - self._hvac_command_at < COMMAND_WINDOW
        )

    def _set_stuck(self, wanted: str, current: str, why: str) -> None:
        """Stop writing trv_mode and raise the repair issue, until VTherm leaves OFF."""
        self.log.warning("trv_mode keeps leaving %s (now %s), %s: corrections stopped", wanted, current, why)
        self._stuck = QuirkIssue(
            ISSUE_TRV_MODE_KEEPS_CHANGING,
            placeholders={"mode": wanted, "current": current},
        )
        self._cancel_command_task()
        self.request_issue_sync()

    def _reset_corrections(self) -> None:
        self._corrections.clear()
        self._command_writes.clear()
        self._signatures.clear()
        self._sent_mode = None
        if self._stuck is not None:
            self._stuck = None
            self.request_issue_sync()

    # -- lifecycle -----------------------------------------------------
    async def async_start(self) -> None:
        """Also watch the trv_mode select."""
        started = self._started
        await super().async_start()
        select = self._entity(ROLE_TRV_MODE)
        if not started and select:
            self._unsubs.append(
                async_track_state_change_event(self.hass, [select], self._on_mode_event)
            )

    async def async_startup(self) -> None:
        """Write the wanted mode once Home Assistant is running."""
        self._enforce("startup", force=False, count=False)

    # -- hooks ---------------------------------------------------------
    async def async_before_underlying_hvac_mode(
        self,
        climate_entity_id: str,
        hvac_mode: str,
        current_hvac_mode: str | None,
        command_cause: str | None,
    ) -> None:
        """Leaving OFF: write the mode at the next valve command. After heat: write it again a bit later.

        ``current_hvac_mode`` is the mode the device shows before the command. The
        hook runs before the command is sent: with direct valve control nothing is
        written here, a write started now could reach the device before the
        hvac_mode. VTherm sends its valve commands after the hvac_mode.
        """
        if climate_entity_id != self.underlying_entity_id:
            return
        mode = str(hvac_mode)
        previous = self._last_sent_mode
        self._last_sent_mode = mode
        leaving_off = mode != HVAC_OFF and current_hvac_mode == HVAC_OFF
        self._write_at_valve_command = False
        if leaving_off:
            # The device may have rebooted meanwhile.
            self._reset_corrections()
            if self._wanted_mode() == TRV_MODE_VALVE:
                # VTherm sends its valve commands after the hvac_mode.
                self._write_at_valve_command = True
            else:
                # Without direct valve control VTherm sends no valve command.
                self._enforce("leaving off", force=True, count=False, vtherm_mode=mode)
        if command_cause is not None:
            # A command of the plugin Follow Device Changes or of the tracking of
            # device changes: writing after it would feed a loop.
            self.log.debug("hvac_mode %s with cause %s: no write after it", mode, command_cause)
            return
        if self._over_valve() or self._wanted_mode() != TRV_MODE_VALVE:
            return
        if (
            not leaving_off
            and mode == previous
            and current_hvac_mode == HVAC_AUTO
            and self._count_signature()
        ):
            return
        self._hvac_command_at = self._now()
        if mode == HVAC_OFF or leaving_off:
            # off: no write while VTherm is off, a Comet would go to auto.
            # Leaving OFF: the first valve command writes the mode.
            self._cancel_command_task()
            return
        if self._stuck is None:
            self._cancel_command_task()
            self._command_task = self.spawn(self._write_after_command(), "trv_mode after hvac_mode")

    async def async_after_valve_command(self, command: ValveCommand) -> None:
        """Remember the opening and check the mode."""
        if str(command.cause) == CAUSE_RECALIBRATION:
            # Forced full strokes: not a regulation opening to remember.
            return
        self._last_opening = int(command.opening_degree)
        if self._max_commanded is None or self._last_opening > self._max_commanded:
            self._max_commanded = self._last_opening
            self.request_issue_sync()
        vtherm_mode = str(command.hvac_mode)
        if self._write_at_valve_command and vtherm_mode != HVAC_OFF:
            self._write_at_valve_command = False
            self._enforce("first valve command after leaving off", force=True, count=False, vtherm_mode=vtherm_mode)
            return
        force = str(command.cause) in (CAUSE_STARTUP, CAUSE_REPAIR)
        self._enforce(f"valve command {command.cause}", force=force, count=not force, vtherm_mode=vtherm_mode)

    # -- writes after a hvac_mode command ------------------------------
    def _cancel_command_task(self) -> None:
        if self._command_task is not None:
            self._command_task.cancel()
            self._command_task = None

    def _count_signature(self) -> bool:
        """Record a repeated command while the device shows auto. True when the quirk stops."""
        now = self._now()
        self._signatures = [t for t in self._signatures if now - t < SIGNATURE_WINDOW]
        self._signatures.append(now)
        self.log.debug("hvac_mode sent again while the device shows auto (%d)", len(self._signatures))
        if len(self._signatures) < SIGNATURE_MAX:
            return False
        state = self._state(self._entity(ROLE_TRV_MODE))
        current = state.state if state is not None else STATE_UNKNOWN
        self._set_stuck(TRV_MODE_VALVE, current, "VTherm keeps sending the same hvac_mode")
        return True

    async def _write_after_command(self) -> None:
        """Write trv_mode 1 and the opening again once the device took the command."""
        await self.async_sleep(COMMAND_SETTLE_DELAY)
        self._command_task = None
        entity_id = self._entity(ROLE_TRV_MODE)
        state = self._state(entity_id)
        if entity_id is None or state is None or state.state == STATE_UNAVAILABLE:
            return
        if self._stuck is not None or self._held_while_off():
            return
        now = self._now()
        self._command_writes = [
            t for t in self._command_writes if now - t < COMMAND_WRITES_WINDOW
        ]
        if self._command_writes and now - self._command_writes[-1] < COMMAND_GAP:
            self._set_stuck(TRV_MODE_VALVE, state.state, "hvac_mode commands come too often")
            return
        if len(self._command_writes) >= MAX_COMMAND_WRITES:
            self._set_stuck(TRV_MODE_VALVE, state.state, "too many hvac_mode commands in an hour")
            return
        self._command_writes.append(now)
        # Written even when the state still shows 1: the reporting may lag.
        self.log.info("trv_mode %s -> %s (after a hvac_mode command)", state.state, TRV_MODE_VALVE)
        self._sent_mode = TRV_MODE_VALVE
        self._sent_at = now
        await self._write_mode(entity_id, TRV_MODE_VALVE)

    # -- mode enforcement ----------------------------------------------
    @callback
    def _on_mode_event(self, event: Event[EventStateChangedData]) -> None:
        if event.data["new_state"] is not None:
            self._enforce("trv_mode changed", force=False, count=True)

    def _enforce(
        self, reason: str, *, force: bool, count: bool, vtherm_mode: str | None = None
    ) -> None:
        """Write the wanted trv_mode when it differs (or always with ``force``).

        Nothing is written while VTherm is off (over_climate). ``vtherm_mode`` is the
        mode of VTherm given by the hook, else its entity state is read.
        """
        entity_id = self._entity(ROLE_TRV_MODE)
        state = self._state(entity_id)
        if entity_id is None or state is None or state.state == STATE_UNAVAILABLE:
            return
        if self._held_while_off(vtherm_mode):
            self.log.debug("VTherm off or not known yet: trv_mode not written (%s)", reason)
            return
        wanted = self._wanted_mode()
        current = state.state
        if not force:
            if current == wanted or self._stuck is not None:
                return
            if self._in_command_window():
                # The task started by the command owns the correction.
                self.log.debug("trv_mode %s just after a hvac_mode command: not corrected", current)
                return
            if (
                self._sent_mode == wanted
                and self._sent_at is not None
                and self._now() - self._sent_at < RESEND_DELAY
            ):
                self.log.debug("trv_mode %s instead of %s, waiting for the device", current, wanted)
                return
        if count:
            now = self._now()
            self._corrections = [t for t in self._corrections if now - t < CORRECTION_WINDOW]
            if len(self._corrections) >= MAX_CORRECTIONS:
                self._set_stuck(wanted, current, f"{MAX_CORRECTIONS} corrections in an hour")
                return
            self._corrections.append(now)
        self.log.info("trv_mode %s -> %s (%s)", current, wanted, reason)
        self._sent_mode = wanted
        self._sent_at = self._now()
        self.spawn(self._write_mode(entity_id, wanted), f"trv_mode {wanted}")

    async def _write_mode(self, entity_id: str, mode: str) -> None:
        data = {"entity_id": entity_id, "option": mode}
        if not await self.call_service("select", "select_option", data):
            return
        if mode == TRV_MODE_VALVE:
            await self._reapply_opening()

    async def _reapply_opening(self) -> None:
        """Write the last opening of VTherm again: the device ignored it in mode 2."""
        position = self._entity(ROLE_VALVE_POSITION)
        if position is None:
            return
        state = self._state(position)
        if state is None or state.state == STATE_UNAVAILABLE:
            return
        opening: float | None = self._last_opening
        if opening is None and self._over_valve():
            # No ValveCommand reaches the quirk: the number holds the last opening.
            opening = to_float(state.state)
        if opening is None:
            return
        value = int(opening) if float(opening).is_integer() else opening
        await self.call_service("number", "set_value", {"entity_id": position, "value": value})

    # -- checks --------------------------------------------------------
    def _effective_max_opening(self) -> float | None:
        """Max opening VTherm uses for this valve, from its state, else from the commands."""
        entity_id = getattr(self.runtime, "entity_id", None)
        state = self.hass.states.get(entity_id) if entity_id else None
        valve = None if state is None else state.attributes.get("vtherm_over_climate_valve")
        valves = valve.get("underlying_valves") if isinstance(valve, dict) else None
        opening = self._configured(VT_CONF_OPENING_DEGREE_LIST)
        mine = valves.get(opening) if isinstance(valves, dict) and opening else None
        if isinstance(mine, dict) and (value := to_float(mine.get("max_opening_degree"))) is not None:
            return value
        return None

    def _configured(self, key: str) -> str | None:
        """Entity of this underlying in a VTherm list of entities."""
        values = self.runtime.entry_infos.get(key) or []
        index = self.underlying_index
        return values[index] if index is not None and index < len(values) else None

    def _check_scale(self) -> QuirkIssue | None:
        """A valve_position up to 255 driven on a percent scale opens at about 39 % at most."""
        position = self._entity(ROLE_VALVE_POSITION)
        state = self._state(position)
        entity_max = None if state is None else to_float(state.attributes.get("max"))
        if entity_max is None or entity_max <= PERCENT_MAX:
            return None
        effective = self._effective_max_opening()
        if effective is None:
            # Without the attribute, a command at 100 shows the percent scale.
            effective = PERCENT_MAX if self._max_commanded == PERCENT_MAX else None
        if effective is None or effective > PERCENT_MAX:
            return None
        return QuirkIssue(
            ISSUE_VALVE_SCALE_PERCENT,
            placeholders={"max": f"{entity_max:g}", "entity": str(position)},
        )

    def _follow_underlying_setting(self) -> str | None:
        """Name of the "follow underlying changes" setting when it is on, else None."""
        state = self._state(getattr(self.runtime, "entity_id", None))
        data = None if state is None else state.attributes.get(ATTR_OVER_CLIMATE)
        if isinstance(data, dict) and data.get(ATTR_FOLLOW_UNDERLYING) is True:
            return ATTR_FOLLOW_UNDERLYING
        switch = er.async_get(self.hass).async_get_entity_id(
            "switch",
            FOLLOW_DEVICE_CHANGES_DOMAIN,
            f"{self.runtime.unique_id}_{FOLLOW_DEVICE_CHANGES_SUFFIX}",
        )
        switch_state = self._state(switch)
        if switch is not None and switch_state is not None and switch_state.state == "on":
            return switch
        return None

    def _check_comet_loop_settings(self) -> QuirkIssue | None:
        """A Comet on over_climate loops with the settings that send the hvac_mode again."""
        settings: list[str] = []
        if self.runtime.entry_infos.get(VT_CONF_REPAIR_INCORRECT_STATE):
            settings.append(VT_CONF_REPAIR_INCORRECT_STATE)
        if follow := self._follow_underlying_setting():
            settings.append(follow)
        if not settings or not self._is_comet():
            return None
        return QuirkIssue(ISSUE_COMET_LOOP_SETTINGS, placeholders={"settings": ", ".join(settings)})

    def check_configuration(self) -> list[QuirkIssue]:
        """Report the settings that prevent the quirk from working."""
        issues: list[QuirkIssue] = []
        # over_valve: the underlying is the opening entity, VTherm has no opening
        # or closing list and no maximum to compare with.
        direct_valve = self._wanted_mode() == TRV_MODE_VALVE and not self._over_valve()

        registry = er.async_get(self.hass)
        for role in (ROLE_TRV_MODE, ROLE_VALVE_POSITION):
            entity_id = self._entity(role)
            entry = registry.async_get(entity_id) if entity_id else None
            if entry is not None and entry.disabled:
                issues.append(QuirkIssue("entity_disabled", placeholders={"entity": entity_id}))

        if direct_valve:
            opening = self._configured(VT_CONF_OPENING_DEGREE_LIST)
            position = self._entity(ROLE_VALVE_POSITION)
            if opening and position and opening != position:
                issues.append(
                    QuirkIssue(
                        "opening_entity_mismatch",
                        placeholders={"entity": str(opening), "expected": position},
                    )
                )
            if closing := self._configured(VT_CONF_CLOSING_DEGREE_LIST):
                issues.append(
                    QuirkIssue(ISSUE_CLOSING_NOT_SUPPORTED, placeholders={"entity": str(closing)})
                )
            if scale := self._check_scale():
                issues.append(scale)
            if loop := self._check_comet_loop_settings():
                issues.append(loop)

        if self._stuck is not None:
            issues.append(self._stuck)
        return issues
