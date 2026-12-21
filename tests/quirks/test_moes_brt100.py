"""Tests of the Moes BRT-100-TRV quirk."""

from __future__ import annotations

import logging
from typing import Any

import pytest
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import DeviceEntry
from pytest_homeassistant.common import MockConfigEntry

from custom_components.vtherm_quirks.quirks import detect_quirk
from custom_components.vtherm_quirks.quirks._tuya_preset import (
    MAX_CORRECTIONS,
    RESEND_DELAY,
)
from custom_components.vtherm_quirks.quirks.moes_brt100 import (
    MAX_SETPOINT_RESENDS,
    SETPOINT_CONFIRM_DELAY,
    MoesBrt100Quirk,
)
from custom_components.vtherm_quirks.quirks.moes_trv601 import MoesTrv601Quirk
from custom_components.vtherm_quirks.quirks.tuya_tv02 import TuyaTv02Quirk

from ..common import CLIMATE, LAST_SENT_KEY, VTHERM_ENTITY_ID, FakeRuntime, advance, flush, vtherm_entry_infos

# Presets of the climate entity of the valve under Zigbee2MQTT.
PRESETS = ["none", "programming", "manual", "temporary_manual", "holiday"]
DELAY = SETPOINT_CONFIRM_DELAY + 1


class BrtSim:
    """A simulated BRT-100-TRV: a climate with presets, recording the services."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self.calls: list[tuple] = []
        hass.services.async_register("climate", "set_preset_mode", self._record("preset", "preset_mode"))
        hass.services.async_register("climate", "set_temperature", self._record("temperature", "temperature"))
        hass.services.async_register("climate", "set_hvac_mode", self._record("hvac", "hvac_mode"))
        # The position and the state of the valve are read only: nothing may write them.
        hass.services.async_register("number", "set_value", self._record("number", "value"))
        hass.services.async_register("valve", "set_valve_position", self._record("valve", "position"))

    def _record(self, kind: str, key: str):
        async def handler(call: ServiceCall) -> None:
            self.calls.append((kind, call.data[key]))

        return handler

    def set(
        self,
        preset: str | None = "manual",
        temperature: float | None = 20.0,
        step: float | None = 1.0,
        **attrs: Any,
    ) -> None:
        """Publish a state of the valve: hvac mode heat only, min 0, max 35."""
        attributes: dict[str, Any] = {
            "hvac_modes": ["heat"],
            "preset_modes": PRESETS,
            "min_temp": 0.0,
            "max_temp": 35.0,
        }
        if temperature is not None:
            attributes["temperature"] = temperature
        if step is not None:
            attributes["target_temp_step"] = step
        if preset is not None:
            attributes["preset_mode"] = preset
        attributes.update(attrs)
        self.hass.states.async_set(CLIMATE, "heat", attributes)

    def kinds(self, kind: str) -> list:
        return [value for k, value in self.calls if k == kind]


class Clock:
    def __init__(self) -> None:
        self.value = 1000.0

    def __call__(self) -> float:
        return self.value

    def pass_delay(self) -> None:
        self.value += RESEND_DELAY + 1


def make_quirk(
    hass: HomeAssistant, mode: str | None = "heat", **options: Any
) -> tuple[MoesBrt100Quirk, BrtSim, Clock, FakeRuntime]:
    sim = BrtSim(hass)
    runtime = FakeRuntime(hass)
    runtime.vtherm_hvac_mode = mode
    quirk = MoesBrt100Quirk(hass, runtime, CLIMATE, {}, MoesBrt100Quirk.resolve_options(options))
    clock = Clock()
    quirk._now = clock  # type: ignore[method-assign]
    return quirk, sim, clock, runtime


def set_vtherm(hass: HomeAssistant, last_sent: float | None = 19.0, mode: str = "heat") -> None:
    """Publish the setpoint VTherm sent to the valve (``underlying_diagnostics``), then its state.

    The state carries the setpoint in its attribute ``temperature`` so that it changes with it and fires an event, as the
    state of VTherm does when its setpoint changes.
    """
    hass.data.setdefault(LAST_SENT_KEY, {})[CLIMATE] = last_sent
    hass.states.async_set(VTHERM_ENTITY_ID, mode, {"temperature": last_sent})


def make_device(
    hass: HomeAssistant,
    model: str | None = None,
    model_id: str | None = None,
    manufacturer: str | None = None,
    domain: str = "mqtt",
) -> DeviceEntry:
    config_entry = MockConfigEntry(domain=domain)
    config_entry.add_to_hass(hass)
    return dr.async_get(hass).async_get_or_create(
        config_entry_id=config_entry.entry_id,
        identifiers={(domain, "dev")},
        manufacturer=manufacturer,
        model=model,
        model_id=model_id,
    )


# ---------------------------------------------------------------------------
# Detection
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "model,model_id,manufacturer",
    [
        # The registry values given by the author of issue #14.
        ("Thermostatic radiator valve", "BRT-100-TRV", "Moes"),
        ("BRT-100-TRV", None, None),
        # Older Zigbee2MQTT: the model id is at the end of the description.
        ("Thermostatic radiator valve (BRT-100-TRV)", None, "Moes"),
        ("thermostatic radiator valve (brt-100-trv)", None, "Moes"),
    ],
)
async def test_match_device(hass: HomeAssistant, model, model_id, manufacturer) -> None:
    device = make_device(hass, model, model_id, manufacturer)
    assert MoesBrt100Quirk.match_device(device)
    # Only one quirk is offered for it.
    assert not TuyaTv02Quirk.match_device(device)
    assert not MoesTrv601Quirk.match_device(device)


@pytest.mark.parametrize(
    "model,model_id,manufacturer",
    [
        # Other Moes valves with the same description and manufacturer.
        ("Thermostatic radiator valve", "TV01-ZB", "Moes"),
        ("Thermostatic radiator valve", "TRV801_1", "Moes"),
        ("Thermostatic radiator valve (TV01-ZB)", None, "Moes"),
        # Description or manufacturer alone.
        ("Thermostatic radiator valve", None, "Moes"),
        ("Thermostatic radiator valve", None, None),
        # A device with no fingerprint in its registry entry, or the fingerprint only.
        ("Thermostatic radiator valve", None, "_TZE200_b6wax7g0"),
        ("TS0601", None, "_TZE200_b6wax7g0"),
        ("TS0601", "_TZE200_b6wax7g0", "Moes"),
        # Other manufacturer, other model.
        ("Zigbee thermostatic radiator valve", "TRVZB", "SONOFF"),
        ("Thermostatic radiator valve", "BRT-100-TRV-X", "Moes"),
        ("Thermostatic radiator valve", "XBRT-100-TRV", "Moes"),
        (None, None, None),
    ],
)
async def test_match_device_rejects_other_devices(hass: HomeAssistant, model, model_id, manufacturer) -> None:
    assert not MoesBrt100Quirk.match_device(make_device(hass, model, model_id, manufacturer))


async def test_match_device_rejects_zha(hass: HomeAssistant) -> None:
    """ZHA is not supported, whatever the names of the device."""
    zha = make_device(hass, "TS0601", None, "_TZE200_b6wax7g0", domain="zha")
    assert not MoesBrt100Quirk.match_device(zha)
    zha_named = make_device(hass, "BRT-100-TRV", "BRT-100-TRV", "Moes", domain="zha")
    assert not MoesBrt100Quirk.match_device(zha_named)


async def test_detect_quirk(hass: HomeAssistant) -> None:
    device = make_device(hass, "Thermostatic radiator valve", "BRT-100-TRV", "Moes")
    infos = vtherm_entry_infos(auto_regulation_mode="auto_regulation_slow")
    assert detect_quirk(device, infos) is MoesBrt100Quirk


def test_roles_and_options() -> None:
    assert MoesBrt100Quirk.entity_roles() == []
    assert MoesBrt100Quirk.resolve_options({}) == {"off_setpoint": 5.0}
    assert MoesBrt100Quirk.resolve_options({"off_setpoint": 7.5}) == {"off_setpoint": 7.5}
    assert MoesBrt100Quirk.underlying_types == {"climate"}
    assert MoesBrt100Quirk.vtherm_scopes == {"over_climate"}


# ---------------------------------------------------------------------------
# Preset manual
# ---------------------------------------------------------------------------
async def test_hook_heat_sends_manual(hass: HomeAssistant) -> None:
    set_vtherm(hass)
    quirk, sim, _, _ = make_quirk(hass)
    sim.set("programming")
    await quirk.async_before_underlying_hvac_mode(CLIMATE, "heat", "heat", None)
    await flush()
    assert sim.calls == [("preset", "manual")]


async def test_hook_for_another_entity_is_ignored(hass: HomeAssistant) -> None:
    quirk, sim, _, _ = make_quirk(hass)
    sim.set("programming")
    await quirk.async_before_underlying_hvac_mode("climate.other", "off", "heat", None)
    await flush()
    assert sim.calls == []


async def test_hook_off_sends_manual_before_the_off_setpoint(hass: HomeAssistant) -> None:
    quirk, sim, _, _ = make_quirk(hass)
    sim.set("programming")
    await quirk.async_before_underlying_hvac_mode(CLIMATE, "off", "heat", None)
    await flush()
    assert sim.calls == [("preset", "manual"), ("temperature", 5.0)]


async def test_correction_in_heat_and_off(hass: HomeAssistant) -> None:
    """The valve leaves manual: the preset is sent again, while VTherm heats or is off."""
    for mode in ("heat", "off"):
        quirk, sim, _, _ = make_quirk(hass, mode=mode)
        sim.set("manual")
        await quirk.async_start()
        sim.set("holiday", temperature=15.0)
        await flush()
        assert sim.calls == [("preset", "manual")]
        await quirk.async_stop()
        hass.states.async_remove(CLIMATE)


async def test_correction_while_off_changes_nothing_else(hass: HomeAssistant) -> None:
    quirk, sim, _, _ = make_quirk(hass, mode="off")
    sim.set("manual", temperature=5.0)
    await quirk.async_start()
    sim.set("none", temperature=5.0)
    await flush()
    assert sim.calls == [("preset", "manual")]  # no mode, no setpoint


async def test_wheel_turn_keeps_manual(hass: HomeAssistant) -> None:
    """A turn of the wheel changes the setpoint only: no preset, no setpoint."""
    set_vtherm(hass, 19.0)
    quirk, sim, _, _ = make_quirk(hass)
    sim.set("manual", temperature=19.0)
    await quirk.async_start()
    sim.set("manual", temperature=20.0)
    await flush()
    await advance(hass, DELAY)
    assert sim.calls == []


async def test_preset_corrections_stop_and_report(hass: HomeAssistant) -> None:
    quirk, sim, clock, _ = make_quirk(hass)
    sim.set("manual")
    await quirk.async_start()
    for _ in range(MAX_CORRECTIONS):
        clock.pass_delay()
        sim.set("none")
        await flush()
        sim.set("manual")
        await flush()
    assert sim.kinds("preset") == ["manual"] * MAX_CORRECTIONS
    clock.pass_delay()
    sim.set("none")
    await flush()
    assert len(sim.kinds("preset")) == MAX_CORRECTIONS
    assert "preset_keeps_changing" in [issue.key for issue in quirk.check_configuration()]


async def test_unavailable_valve(hass: HomeAssistant) -> None:
    quirk, sim, _, _ = make_quirk(hass)
    hass.states.async_set(CLIMATE, "unavailable", {})
    await quirk.async_start()
    await quirk.async_before_underlying_hvac_mode(CLIMATE, "heat", None, None)
    await quirk.async_before_underlying_hvac_mode(CLIMATE, "off", "heat", None)
    await flush()
    await advance(hass, DELAY)
    assert sim.calls == []


# ---------------------------------------------------------------------------
# Off setpoint
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("mode", ["off", "sleep"])
async def test_off_and_sleep_send_the_off_setpoint(hass: HomeAssistant, mode: str) -> None:
    quirk, sim, _, _ = make_quirk(hass)
    sim.set("manual", temperature=19.0)
    await quirk.async_before_underlying_hvac_mode(CLIMATE, mode, "heat", None)
    await flush()
    # The valve keeps manual: no preset. The hvac mode is never written.
    assert sim.calls == [("temperature", 5.0)]


async def test_off_setpoint_option(hass: HomeAssistant) -> None:
    quirk, sim, _, _ = make_quirk(hass, off_setpoint=7.5)
    sim.set("manual")
    await quirk.async_before_underlying_hvac_mode(CLIMATE, "off", "heat", None)
    assert sim.calls == [("temperature", 7.5)]


@pytest.mark.parametrize("option,expected", [(2.0, 4.0), (35.0, 30.0)])
async def test_off_setpoint_is_bounded_by_the_climate(
    hass: HomeAssistant, option: float, expected: float
) -> None:
    quirk, sim, _, _ = make_quirk(hass, off_setpoint=option)
    sim.set("manual", min_temp=4.0, max_temp=30.0)
    await quirk.async_before_underlying_hvac_mode(CLIMATE, "off", "heat", None)
    assert sim.calls == [("temperature", expected)]


async def test_off_setpoint_is_sent_once_while_off(hass: HomeAssistant) -> None:
    quirk, sim, _, _ = make_quirk(hass)
    sim.set("manual")
    await quirk.async_before_underlying_hvac_mode(CLIMATE, "off", "heat", None)
    await quirk.async_before_underlying_hvac_mode(CLIMATE, "off", "heat", None)
    await quirk.async_before_underlying_hvac_mode(CLIMATE, "sleep", "heat", None)
    assert sim.kinds("temperature") == [5.0]
    # Heat, then off again: a new off.
    await quirk.async_before_underlying_hvac_mode(CLIMATE, "heat", "heat", None)
    await quirk.async_before_underlying_hvac_mode(CLIMATE, "off", "heat", None)
    assert sim.kinds("temperature") == [5.0, 5.0]


async def test_off_setpoint_is_written_once_at_startup(hass: HomeAssistant) -> None:
    """HA starts with VTherm off: VTherm sends off, the first hook has no previous mode."""
    quirk, sim, _, _ = make_quirk(hass, mode="off")
    sim.set("manual", temperature=19.0)
    set_vtherm(hass, last_sent=19.0, mode="off")
    await quirk.async_start()
    await flush()
    await advance(hass, DELAY)
    assert sim.calls == []  # nothing before the hook
    await quirk.async_before_underlying_hvac_mode(CLIMATE, "off", None, None)
    await flush()
    assert sim.kinds("temperature") == [5.0]
    # The valve reports it: confirmed, nothing more. VTherm off again: still once.
    sim.set("manual", temperature=5.0)
    await flush()
    await quirk.async_before_underlying_hvac_mode(CLIMATE, "off", "heat", None)
    await advance(hass, DELAY)
    assert sim.kinds("temperature") == [5.0]


async def test_off_setpoint_written_when_the_valve_comes_back(hass: HomeAssistant) -> None:
    quirk, sim, _, _ = make_quirk(hass, mode="off")
    hass.states.async_set(CLIMATE, "unavailable", {})
    await quirk.async_start()
    await quirk.async_before_underlying_hvac_mode(CLIMATE, "off", "heat", None)
    await flush()
    await advance(hass, DELAY)
    assert sim.calls == []
    # The valve is back, VTherm still off: written once.
    sim.set("manual", temperature=19.0)
    await flush()
    assert sim.kinds("temperature") == [5.0]
    # More states of the valve and more off hooks: no other write, until the check.
    sim.set("manual", temperature=19.0, battery=80)
    await flush()
    await quirk.async_before_underlying_hvac_mode(CLIMATE, "off", "off", None)
    assert sim.kinds("temperature") == [5.0]
    sim.set("manual", temperature=5.0)
    await flush()
    await advance(hass, DELAY)
    assert sim.kinds("temperature") == [5.0]


async def test_off_then_heat_before_the_valve_comes_back(hass: HomeAssistant) -> None:
    quirk, sim, _, _ = make_quirk(hass)
    hass.states.async_set(CLIMATE, "unavailable", {})
    await quirk.async_start()
    await quirk.async_before_underlying_hvac_mode(CLIMATE, "off", "heat", None)
    await quirk.async_before_underlying_hvac_mode(CLIMATE, "heat", "off", None)
    sim.set("manual", temperature=19.0)
    await flush()
    assert sim.kinds("temperature") == []


async def test_off_setpoint_never_confirmed_after_the_valve_comes_back(hass: HomeAssistant) -> None:
    quirk, sim, _, _ = make_quirk(hass)
    hass.states.async_set(CLIMATE, "unavailable", {})
    await quirk.async_start()
    await quirk.async_before_underlying_hvac_mode(CLIMATE, "off", "heat", None)
    sim.set("manual", temperature=19.0)
    await flush()
    for _ in range(MAX_SETPOINT_RESENDS + 3):
        await advance(hass, DELAY)
    # One write and the resends, no more.
    assert sim.kinds("temperature") == [5.0] * (1 + MAX_SETPOINT_RESENDS)
    assert "setpoint_not_confirmed" in [issue.key for issue in quirk.check_configuration()]


async def test_off_setpoint_is_confirmed_and_resent(hass: HomeAssistant) -> None:
    quirk, sim, _, _ = make_quirk(hass)
    sim.set("manual", temperature=19.0)
    await quirk.async_start()
    await quirk.async_before_underlying_hvac_mode(CLIMATE, "off", "heat", None)
    await flush()
    # The valve does not report it: written again after the delay.
    await advance(hass, DELAY)
    assert sim.kinds("temperature") == [5.0, 5.0]
    # The valve reports it: nothing more.
    sim.set("manual", temperature=5.0)
    await flush()
    await advance(hass, DELAY)
    assert sim.kinds("temperature") == [5.0, 5.0]


async def test_wheel_turn_while_off_is_left_alone(hass: HomeAssistant) -> None:
    quirk, sim, _, _ = make_quirk(hass, mode="off")
    sim.set("manual", temperature=19.0)
    await quirk.async_start()
    await quirk.async_before_underlying_hvac_mode(CLIMATE, "off", "heat", None)
    sim.set("manual", temperature=5.0)  # confirmed
    await flush()
    sim.calls.clear()
    sim.set("manual", temperature=21.0)  # the user turns the wheel
    await flush()
    await advance(hass, DELAY)
    assert sim.calls == []


async def test_preset_lost_while_vtherm_is_off(hass: HomeAssistant) -> None:
    """After the off setpoint, the valve goes back to its schedule: manual is sent, no setpoint."""
    quirk, sim, _, _ = make_quirk(hass, mode="off")
    sim.set("manual", temperature=19.0)
    await quirk.async_start()
    await quirk.async_before_underlying_hvac_mode(CLIMATE, "off", "heat", None)
    sim.set("manual", temperature=5.0)
    await flush()
    sim.calls.clear()
    sim.set("programming", temperature=5.0)
    await flush()
    assert sim.calls == [("preset", "manual")]


# ---------------------------------------------------------------------------
# Heat again after off
# ---------------------------------------------------------------------------
async def test_heat_after_off_writes_nothing_and_resends_when_missing(hass: HomeAssistant) -> None:
    set_vtherm(hass, last_sent=19.5, mode="off")
    quirk, sim, _, runtime = make_quirk(hass, mode="off")
    sim.set("manual", temperature=19.5)
    await quirk.async_start()
    await quirk.async_before_underlying_hvac_mode(CLIMATE, "off", "heat", None)
    sim.set("manual", temperature=5.0)
    await flush()
    sim.calls.clear()
    # VTherm heats again: the quirk writes nothing itself.
    runtime.vtherm_hvac_mode = "heat"
    await quirk.async_before_underlying_hvac_mode(CLIMATE, "heat", "heat", None)
    await flush()
    assert sim.calls == []
    # The valve still reports the off setpoint at the check: the setpoint of VTherm is sent again.
    await advance(hass, DELAY)
    assert sim.calls == [("temperature", 19.5)]


async def test_heat_after_off_not_resent_when_vtherm_resent(hass: HomeAssistant) -> None:
    set_vtherm(hass, last_sent=19.0, mode="off")
    quirk, sim, _, runtime = make_quirk(hass, mode="off")
    sim.set("manual", temperature=19.0)
    await quirk.async_start()
    await quirk.async_before_underlying_hvac_mode(CLIMATE, "off", "heat", None)
    sim.set("manual", temperature=5.0)
    await flush()
    sim.calls.clear()
    runtime.vtherm_hvac_mode = "heat"
    await quirk.async_before_underlying_hvac_mode(CLIMATE, "heat", "heat", None)
    # VTherm sends its setpoint again, and the valve reports it.
    sim.set("manual", temperature=19.0)
    await flush()
    await advance(hass, DELAY)
    assert sim.calls == []


# ---------------------------------------------------------------------------
# Setpoint confirmation
# ---------------------------------------------------------------------------
async def test_vtherm_setpoint_reported(hass: HomeAssistant) -> None:
    set_vtherm(hass, last_sent=19.0)
    quirk, sim, _, _ = make_quirk(hass)
    sim.set("manual", temperature=19.0)
    await quirk.async_start()
    set_vtherm(hass, last_sent=20.0)
    await flush()
    sim.set("manual", temperature=20.0)
    await flush()
    await advance(hass, DELAY)
    assert sim.calls == []


async def test_vtherm_setpoint_missing_is_sent_again(hass: HomeAssistant) -> None:
    set_vtherm(hass, last_sent=19.0)
    quirk, sim, _, _ = make_quirk(hass)
    sim.set("manual", temperature=19.0)
    await quirk.async_start()
    set_vtherm(hass, last_sent=20.0)
    await flush()
    await advance(hass, 10)
    assert sim.calls == []  # not before the delay
    await advance(hass, DELAY)
    assert sim.calls == [("temperature", 20.0)]


async def test_no_pending_write_at_startup_or_without_change(hass: HomeAssistant) -> None:
    set_vtherm(hass, last_sent=20.0)
    quirk, sim, _, _ = make_quirk(hass)
    sim.set("manual", temperature=19.0)
    await quirk.async_start()
    await flush()
    set_vtherm(hass, last_sent=20.0, mode="heat")  # same setpoint
    await flush()
    await advance(hass, DELAY)
    assert sim.calls == []


async def test_wheel_turn_with_no_pending_write(hass: HomeAssistant) -> None:
    set_vtherm(hass, last_sent=19.0)
    quirk, sim, _, _ = make_quirk(hass)
    sim.set("manual", temperature=19.0)
    await quirk.async_start()
    set_vtherm(hass, last_sent=20.0)
    sim.set("manual", temperature=20.0)
    await flush()
    await advance(hass, DELAY)
    sim.set("manual", temperature=22.0)  # the wheel, after the write was confirmed
    await flush()
    await advance(hass, DELAY)
    assert sim.calls == []


@pytest.mark.parametrize("reported", [19.0, 20.0, 19.5])
async def test_half_degree_setpoint_reported_at_the_step(hass: HomeAssistant, reported: float) -> None:
    """19.5 written, 19 or 20 reported by a valve of step 1: confirmed."""
    set_vtherm(hass, last_sent=18.0)
    quirk, sim, _, _ = make_quirk(hass)
    sim.set("manual", temperature=18.0)
    await quirk.async_start()
    set_vtherm(hass, last_sent=19.5)
    sim.set("manual", temperature=reported)
    await flush()
    await advance(hass, DELAY)
    assert sim.calls == []


async def test_lost_write_of_one_step_is_sent_again(hass: HomeAssistant) -> None:
    """19 -> 20 lost (the valve stays at 19): 1 is more than half of the step."""
    set_vtherm(hass, last_sent=19.0)
    quirk, sim, _, _ = make_quirk(hass)
    sim.set("manual", temperature=19.0)
    await quirk.async_start()
    set_vtherm(hass, last_sent=20.0)
    await flush()
    await advance(hass, DELAY)
    assert sim.calls == [("temperature", 20.0)]


async def test_tolerance_without_target_temp_step(hass: HomeAssistant) -> None:
    set_vtherm(hass, last_sent=19.0)
    quirk, sim, _, _ = make_quirk(hass)
    sim.set("manual", temperature=19.0, step=None)
    await quirk.async_start()
    set_vtherm(hass, last_sent=19.25)  # within 0.25: reported
    await flush()
    await advance(hass, DELAY)
    assert sim.calls == []
    set_vtherm(hass, last_sent=19.6)  # more than 0.25: missing
    await flush()
    await advance(hass, DELAY)
    assert sim.calls == [("temperature", 19.6)]


async def test_half_step_is_inclusive_for_a_step_of_half_a_degree(hass: HomeAssistant) -> None:
    set_vtherm(hass, last_sent=19.0)
    quirk, sim, _, _ = make_quirk(hass)
    sim.set("manual", temperature=19.0, step=0.5)
    await quirk.async_start()
    set_vtherm(hass, last_sent=19.25)  # exactly half of the step
    await flush()
    await advance(hass, DELAY)
    assert sim.calls == []


async def test_resends_stop_and_report(hass: HomeAssistant) -> None:
    set_vtherm(hass, last_sent=19.0)
    quirk, sim, _, _ = make_quirk(hass)
    sim.set("manual", temperature=19.0)
    await quirk.async_start()
    set_vtherm(hass, last_sent=21.0)
    await flush()
    for _ in range(MAX_SETPOINT_RESENDS):
        await advance(hass, DELAY)
    assert sim.kinds("temperature") == [21.0] * MAX_SETPOINT_RESENDS
    assert quirk.check_configuration() == []
    await advance(hass, DELAY)
    assert sim.kinds("temperature") == [21.0] * MAX_SETPOINT_RESENDS
    issues = quirk.check_configuration()
    assert [(issue.key, dict(issue.placeholders)) for issue in issues] == [
        (
            "setpoint_not_confirmed",
            {"setpoint": "21", "current": "19.0", "count": str(1 + MAX_SETPOINT_RESENDS)},
        )
    ]
    # Nothing more is sent.
    await advance(hass, DELAY)
    assert len(sim.kinds("temperature")) == MAX_SETPOINT_RESENDS


async def test_repair_cleared_when_the_valve_reports_the_setpoint(hass: HomeAssistant) -> None:
    set_vtherm(hass, last_sent=19.0)
    quirk, sim, _, _ = make_quirk(hass)
    sim.set("manual", temperature=19.0)
    await quirk.async_start()
    set_vtherm(hass, last_sent=21.0)
    await flush()
    for _ in range(MAX_SETPOINT_RESENDS + 1):
        await advance(hass, DELAY)
    assert quirk.check_configuration()
    sim.set("manual", temperature=21.0)
    await flush()
    assert quirk.check_configuration() == []


async def test_repair_cleared_by_a_new_write(hass: HomeAssistant) -> None:
    set_vtherm(hass, last_sent=19.0)
    quirk, sim, _, _ = make_quirk(hass)
    sim.set("manual", temperature=19.0)
    await quirk.async_start()
    set_vtherm(hass, last_sent=21.0)
    await flush()
    for _ in range(MAX_SETPOINT_RESENDS + 1):
        await advance(hass, DELAY)
    assert quirk.check_configuration()
    set_vtherm(hass, last_sent=22.0)
    await flush()
    assert quirk.check_configuration() == []


async def test_no_fallback_without_a_setpoint_sent(hass: HomeAssistant) -> None:
    """Without a setpoint sent by VTherm its target is not used: nothing is written."""
    quirk, sim, _, runtime = make_quirk(hass)
    runtime.target_temperature = 21.0
    runtime.regulated_target_temperature = 21.0
    sim.set("manual", temperature=18.0)
    await quirk.async_start()
    await quirk.async_before_underlying_hvac_mode(CLIMATE, "heat", "heat", None)
    await flush()
    await advance(hass, DELAY)
    assert sim.calls == []


async def test_legacy_attribute_used_without_diagnostics(hass: HomeAssistant) -> None:
    """A core older than VTherm 12.1.1 publishes the setpoint in an attribute: it is confirmed (issue 14)."""
    hass.states.async_set(
        VTHERM_ENTITY_ID,
        "heat",
        {"vtherm_over_climate": {"underlying_temperature_tracking": {"underlyings": {CLIMATE: {"last_sent_temperature": 21.0}}}}},
    )
    quirk, sim, _, _ = make_quirk(hass)
    sim.set("manual", temperature=18.0)
    await quirk.async_start()
    await quirk.async_before_underlying_hvac_mode(CLIMATE, "heat", "heat", None)
    await flush()
    await advance(hass, DELAY)
    assert sim.kinds("temperature") == [21.0]


async def test_no_source_warns_once(hass: HomeAssistant, caplog: pytest.LogCaptureFixture) -> None:
    """No diagnostics and no legacy attribute: nothing is confirmed, one warning only."""
    hass.states.async_set(VTHERM_ENTITY_ID, "heat", {})
    quirk, sim, _, _ = make_quirk(hass)
    sim.set("manual", temperature=18.0)
    with caplog.at_level(logging.WARNING):
        await quirk.async_start()
        for temperature in (19.0, 20.0, 21.0):
            hass.states.async_set(VTHERM_ENTITY_ID, "heat", {"temperature": temperature})
            await flush()
        await advance(hass, DELAY)
    assert sim.calls == []
    assert len([r for r in caplog.records if "No setpoint sent by VTherm" in r.getMessage()]) == 1


async def test_diagnostics_of_another_underlying_are_ignored(hass: HomeAssistant) -> None:
    """The setpoint sent to another underlying of the VTherm is not the one of this valve."""
    hass.data[LAST_SENT_KEY] = {"climate.other": 21.0}
    hass.states.async_set(VTHERM_ENTITY_ID, "heat", {})
    quirk, sim, _, _ = make_quirk(hass)
    sim.set("manual", temperature=18.0)
    await quirk.async_start()
    await quirk.async_before_underlying_hvac_mode(CLIMATE, "heat", "heat", None)
    await flush()
    await advance(hass, DELAY)
    assert sim.calls == []


async def test_wheel_turn_during_a_mode_change_without_a_sent_setpoint(hass: HomeAssistant) -> None:
    """Mode change with no setpoint sent by VTherm, wheel turned during the delay: no write."""
    quirk, sim, _, runtime = make_quirk(hass, mode="off")
    runtime.target_temperature = 21.0
    sim.set("manual", temperature=18.0)
    await quirk.async_start()
    await quirk.async_before_underlying_hvac_mode(CLIMATE, "heat", "off", None)
    await flush()
    sim.calls.clear()
    sim.set("manual", temperature=24.0)  # the user turns the wheel
    await flush()
    await advance(hass, DELAY)
    assert sim.calls == []


async def test_off_to_heat_confirms_the_setpoint_vtherm_sends(hass: HomeAssistant) -> None:
    """The normal case: the attribute changes after the mode, the valve misses it, it is resent."""
    set_vtherm(hass, last_sent=19.0, mode="off")
    quirk, sim, _, runtime = make_quirk(hass, mode="off")
    sim.set("manual", temperature=5.0)
    await quirk.async_start()
    runtime.vtherm_hvac_mode = "heat"
    await quirk.async_before_underlying_hvac_mode(CLIMATE, "heat", "off", None)
    set_vtherm(hass, last_sent=21.0, mode="heat")
    await flush()
    await advance(hass, DELAY)
    assert sim.calls == [("temperature", 21.0)]


async def test_nothing_confirmed_without_any_setpoint(hass: HomeAssistant) -> None:
    quirk, sim, _, _ = make_quirk(hass)
    sim.set("manual", temperature=18.0)
    await quirk.async_start()
    await quirk.async_before_underlying_hvac_mode(CLIMATE, "heat", "heat", None)
    await flush()
    await advance(hass, DELAY)
    assert sim.calls == []


async def test_stop_cancels_the_check(hass: HomeAssistant) -> None:
    set_vtherm(hass, last_sent=19.0)
    quirk, sim, _, _ = make_quirk(hass)
    sim.set("manual", temperature=19.0)
    await quirk.async_start()
    set_vtherm(hass, last_sent=20.0)
    await flush()
    await quirk.async_stop()
    await advance(hass, DELAY)
    assert sim.calls == []


# ---------------------------------------------------------------------------
# No valve position control
# ---------------------------------------------------------------------------
async def test_no_call_touches_position_or_state(hass: HomeAssistant) -> None:
    set_vtherm(hass, last_sent=19.0)
    quirk, sim, _, _ = make_quirk(hass)
    sim.set("manual", temperature=19.0)
    await quirk.async_start()
    sim.set("manual", temperature=19.0, position=80, valve_state="open")
    await quirk.async_before_underlying_hvac_mode(CLIMATE, "off", "heat", None)
    set_vtherm(hass, last_sent=20.0)
    sim.set("programming", temperature=19.0, position=0, valve_state="closed")
    await flush()
    for _ in range(MAX_SETPOINT_RESENDS + 1):
        await advance(hass, DELAY)
    assert sim.calls  # something was sent
    assert {kind for kind, _ in sim.calls} <= {"preset", "temperature"}
