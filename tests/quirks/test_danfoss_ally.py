"""Tests of the Danfoss Ally quirk.

There is no Danfoss hardware: the valve is a simulated number entity that records
every service call, and the room temperature is a fake runtime attribute.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import pytest
from homeassistant.core import CoreState, HomeAssistant, ServiceCall
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import MockConfigEntry

from custom_components.vtherm_quirks.quirks import compatible_quirks, detect_quirk
from custom_components.vtherm_quirks.quirks.danfoss_ally import (
    ALLY_MODELS,
    MIN_WRITE_INTERVAL,
    REFRESH_INTERVAL,
    DanfossAllyQuirk,
)

from ..common import CLIMATE, VTHERM_ENTITY_ID, FakeRuntime, advance, flush, vtherm_entry_infos

EXTERNAL = "number.ally_external_measured_room_sensor"
ENTITIES = {"external_measured_room_sensor": EXTERNAL}
# Just past the 5 minutes and the 25 minutes delays.
THROTTLE = MIN_WRITE_INTERVAL + 1
REFRESH = REFRESH_INTERVAL + 1


class AllySim:
    """A simulated Ally: the external sensor number and the services of the valve.

    Every service call is recorded. The valve position, the setpoint and the HVAC
    mode services are registered too, so that a write to them would show.
    """

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self.writes: list[Any] = []
        self.others: list[tuple] = []
        hass.states.async_set(EXTERNAL, "-8000")
        hass.services.async_register("number", "set_value", self._set_value)
        for domain, service in (
            ("climate", "set_temperature"),
            ("climate", "set_hvac_mode"),
            ("climate", "set_preset_mode"),
            ("valve", "set_valve_position"),
        ):
            hass.services.async_register(domain, service, self._other(domain, service))

    async def _set_value(self, call: ServiceCall) -> None:
        if call.data["entity_id"] != EXTERNAL:
            self.others.append(("number", call.data["entity_id"], call.data["value"]))
            return
        self.writes.append(call.data["value"])
        self.hass.states.async_set(EXTERNAL, str(call.data["value"]))

    def _other(self, domain: str, service: str):
        async def handler(call: ServiceCall) -> None:
            self.others.append((domain, service, dict(call.data)))

        return handler

    def clear(self) -> None:
        self.writes.clear()


def set_temperature(hass: HomeAssistant, runtime: FakeRuntime, value: Any) -> None:
    """Change the room temperature of VTherm and publish its state, as VTherm does."""
    runtime.current_temperature = value
    hass.states.async_set(VTHERM_ENTITY_ID, "heat", {"current_temperature": value})


async def make_quirk(
    hass: HomeAssistant,
    temperature: Any = 21.0,
    *,
    start: bool = True,
    entry_infos: dict | None = None,
) -> tuple[DanfossAllyQuirk, AllySim, FakeRuntime]:
    """A quirk on a known room temperature. When ``start``, the first write is done and cleared."""
    sim = AllySim(hass)
    runtime = FakeRuntime(hass, entry_infos if entry_infos is not None else vtherm_entry_infos())
    runtime.current_temperature = temperature
    hass.states.async_set(VTHERM_ENTITY_ID, "heat", {"current_temperature": temperature})
    hass.states.async_set(CLIMATE, "heat", {"temperature": 20.0})
    quirk = DanfossAllyQuirk(hass, runtime, CLIMATE, ENTITIES, DanfossAllyQuirk.resolve_options({}))
    if start:
        await quirk.async_start()
        await flush()
    return quirk, sim, runtime


def make_device(
    hass: HomeAssistant,
    model: str | None = None,
    model_id: str | None = None,
    domain: str = "mqtt",
    manufacturer: str | None = "Danfoss",
) -> dr.DeviceEntry:
    config_entry = MockConfigEntry(domain=domain)
    config_entry.add_to_hass(hass)
    return dr.async_get(hass).async_get_or_create(
        config_entry_id=config_entry.entry_id,
        identifiers={(domain, "ally")},
        manufacturer=manufacturer,
        model=model,
        model_id=model_id,
    )


# ---------------------------------------------------------------------------
# Detection
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("model", ALLY_MODELS)
def test_detects_each_model(hass: HomeAssistant, model: str) -> None:
    assert DanfossAllyQuirk.match_device(make_device(hass, model=model))


@pytest.mark.parametrize("model_id", ALLY_MODELS)
def test_detects_each_model_id(hass: HomeAssistant, model_id: str) -> None:
    """The Home Assistant discovery of Zigbee2MQTT puts the Z2M model in ``model_id``."""
    assert DanfossAllyQuirk.match_device(make_device(hass, model="Whatever", model_id=model_id))


@pytest.mark.parametrize(
    "model,model_id",
    [
        ("Ally thermostat", "014G2461"),  # Danfoss Ally, as Zigbee2MQTT sends it
        ("Ally thermostat", "014G2463"),  # white label
        ("Popp radiator thermostat", "701721"),  # Popp
    ],
)
def test_detects_the_device_as_zigbee2mqtt_registers_it(hass: HomeAssistant, model: str, model_id: str) -> None:
    """Zigbee2MQTT sends ``model = definition.description`` and ``model_id = definition.model``."""
    device = make_device(hass, model=model, model_id=model_id, manufacturer="Danfoss")
    assert DanfossAllyQuirk.match_device(device)
    assert detect_quirk(device, vtherm_entry_infos()) is DanfossAllyQuirk


@pytest.mark.parametrize(
    "model,model_id",
    [
        ("014g2461", None),
        (" 014G2461 ", None),
        ("Ally thermostat (014G2461)", None),
        ("Radiator thermostat (701721)", "x"),
        (None, "014g2463"),
        ("x", " 701721 "),
        ("Zigbee thermostat (701721)", None),
    ],
)
def test_detection_ignores_case_and_description(
    hass: HomeAssistant, model: str | None, model_id: str | None
) -> None:
    assert DanfossAllyQuirk.match_device(make_device(hass, model=model, model_id=model_id))


@pytest.mark.parametrize(
    "model,model_id",
    [
        ("Ally", None),  # the marketing name alone is not an identifier
        ("Ally", "Ally"),
        ("Danfoss Ally", None),
        ("014G2462", None),  # another Danfoss model
        ("eTRV0200", "eTRV0200"),
        ("Ally thermostat", "eTRV0100"),  # Zigbee level id: never in the Home Assistant registry, not matched
        ("Living Connect", "014G0013"),
        (None, None),
        ("014G2461 extra", None),  # not exact, not "(model)"
        ("x014G2461", None),
    ],
)
def test_other_models_are_not_detected(hass: HomeAssistant, model: str | None, model_id: str | None) -> None:
    assert not DanfossAllyQuirk.match_device(make_device(hass, model=model, model_id=model_id))


@pytest.mark.parametrize("domain", ["zha", "hue", "tuya"])
def test_other_integrations_are_not_detected(hass: HomeAssistant, domain: str) -> None:
    """ZHA is not covered, whatever the model."""
    device = make_device(hass, model="014G2461", model_id="014G2461", domain=domain)
    assert not DanfossAllyQuirk.match_device(device)


def test_offered_for_over_climate_only(hass: HomeAssistant) -> None:
    device = make_device(hass, model="014G2461")
    assert detect_quirk(device, vtherm_entry_infos()) is DanfossAllyQuirk
    assert DanfossAllyQuirk in compatible_quirks(vtherm_entry_infos(auto_regulation_mode="auto_regulation_slow"))
    for thermostat_type in ("thermostat_over_switch", "thermostat_over_valve"):
        assert DanfossAllyQuirk not in compatible_quirks({"thermostat_type": thermostat_type})
    assert detect_quirk(make_device(hass, model="Ally", domain="zha"), vtherm_entry_infos()) is None


def test_discovers_the_external_sensor(hass: HomeAssistant) -> None:
    device = make_device(hass, model="014G2461")
    config_entry = MockConfigEntry(domain="mqtt")
    config_entry.add_to_hass(hass)
    registry = er.async_get(hass)
    entity = registry.async_get_or_create(
        "number",
        "mqtt",
        "0x00124b0003_external_measured_room_sensor_zigbee2mqtt",
        config_entry=config_entry,
        device_id=device.id,
        suggested_object_id="ally_external_measured_room_sensor",
    )
    other = registry.async_get_or_create(
        "number",
        "mqtt",
        "0x00124b0003_load_room_mean_zigbee2mqtt",
        config_entry=config_entry,
        device_id=device.id,
        suggested_object_id="ally_load_room_mean",
    )
    assert other.entity_id != entity.entity_id
    assert DanfossAllyQuirk.discover_entities(hass, device) == {"external_measured_room_sensor": entity.entity_id}
    assert [role.key for role in DanfossAllyQuirk.entity_roles()] == ["external_measured_room_sensor"]
    assert DanfossAllyQuirk.entity_roles()[0].required


# ---------------------------------------------------------------------------
# Scaled value
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "temperature,expected",
    [
        (21.0, 2100),
        (21.34, 2134),
        (21.345, 2134),  # rounded to an integer of 0.01 °C
        (0.0, 0),
        (-5.5, -550),
        (35.0, 3500),
        (36.0, 3500),
        (80.0, 3500),
        (1e308, 3500),  # the scaling overflows to inf: clamped, never an exception
        (-79.99, -7999),
        (-79.994, -7999),
    ],
)
async def test_writes_the_scaled_temperature(hass: HomeAssistant, temperature: float, expected: int) -> None:
    quirk, sim, _ = await make_quirk(hass, temperature)
    assert sim.writes == [expected]
    assert isinstance(sim.writes[0], int)
    await quirk.async_stop()


@pytest.mark.parametrize("temperature", [-85.0, -80.0, -79.996, -1000.0, float("-inf"), -1e308])
async def test_value_below_the_lower_bound_is_not_written(hass: HomeAssistant, temperature: float) -> None:
    quirk, sim, _ = await make_quirk(hass, temperature)
    assert sim.writes == []
    await advance(hass, REFRESH)
    assert sim.writes == []
    await quirk.async_stop()


async def test_no_written_value_is_outside_the_bounds(hass: HomeAssistant) -> None:
    """Over a wide range, the valve never gets -8000 or a value outside -7999..3500."""
    quirk, sim, runtime = await make_quirk(hass, 20.0)
    for tenth in range(-1200, 1200, 7):
        set_temperature(hass, runtime, tenth / 10)
        await advance(hass, THROTTLE)
    assert sim.writes
    assert all(-7999 <= value <= 3500 for value in sim.writes)
    assert -8000 not in sim.writes
    assert sim.writes[-1] == 3500
    await quirk.async_stop()


# ---------------------------------------------------------------------------
# Unknown temperature
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("unknown", [None, "unknown", "unavailable", "abc", float("nan"), True])
async def test_unknown_temperature_writes_nothing(hass: HomeAssistant, unknown: Any) -> None:
    quirk, sim, _ = await make_quirk(hass, unknown)
    assert sim.writes == []
    await advance(hass, REFRESH)
    assert sim.writes == []
    assert sim.others == []
    await quirk.async_stop()


async def test_writes_again_once_the_temperature_is_known(hass: HomeAssistant) -> None:
    """A refresh with an unknown temperature writes nothing, the next change writes."""
    quirk, sim, runtime = await make_quirk(hass, 21.0)
    assert sim.writes == [2100]
    sim.clear()
    set_temperature(hass, runtime, None)
    await advance(hass, REFRESH)  # refresh with an unknown temperature
    assert sim.writes == []
    set_temperature(hass, runtime, 21.0)  # same temperature as the last write
    await flush()
    assert sim.writes == [2100]
    await quirk.async_stop()


async def test_startup_writes_once_when_the_temperature_is_known(hass: HomeAssistant) -> None:
    sim = AllySim(hass)
    runtime = FakeRuntime(hass, vtherm_entry_infos())
    set_temperature(hass, runtime, 21.0)
    quirk = DanfossAllyQuirk(hass, runtime, CLIMATE, ENTITIES, DanfossAllyQuirk.resolve_options({}))
    await quirk.async_start()
    await flush()
    assert sim.writes == [2100]  # at start, without waiting for a change
    await advance(hass, REFRESH_INTERVAL - 1)
    assert sim.writes == [2100]  # and only once before the refresh
    await quirk.async_stop()


async def test_unknown_at_start_then_known(hass: HomeAssistant) -> None:
    quirk, sim, runtime = await make_quirk(hass, None)
    assert sim.writes == []
    set_temperature(hass, runtime, 19.5)
    await flush()
    assert sim.writes == [1950]
    await quirk.async_stop()


# ---------------------------------------------------------------------------
# Changes and refresh
# ---------------------------------------------------------------------------
async def test_change_of_less_than_a_tenth_is_not_written(hass: HomeAssistant) -> None:
    quirk, sim, runtime = await make_quirk(hass, 21.0)
    sim.clear()
    await advance(hass, THROTTLE)
    set_temperature(hass, runtime, 21.09)
    await flush()
    set_temperature(hass, runtime, 20.91)
    await flush()
    assert sim.writes == []
    await quirk.async_stop()


async def test_change_of_a_tenth_is_written(hass: HomeAssistant) -> None:
    quirk, sim, runtime = await make_quirk(hass, 21.0)
    sim.clear()
    await advance(hass, THROTTLE)
    set_temperature(hass, runtime, 21.1)
    await flush()
    assert sim.writes == [2110]
    await quirk.async_stop()


async def test_changes_are_written_every_5_minutes_at_most(hass: HomeAssistant) -> None:
    """A change right after a write waits for the end of the 5 minutes, and only the last one is written."""
    quirk, sim, runtime = await make_quirk(hass, 21.0)
    assert sim.writes == [2100]
    sim.clear()
    set_temperature(hass, runtime, 21.5)
    await flush()
    set_temperature(hass, runtime, 22.0)
    await flush()
    assert sim.writes == []  # within 5 minutes of the first write
    await advance(hass, MIN_WRITE_INTERVAL - 1)
    assert sim.writes == []
    await advance(hass, THROTTLE)
    assert sim.writes == [2200]
    # The write starts a new delay.
    sim.clear()
    set_temperature(hass, runtime, 23.0)
    await flush()
    assert sim.writes == []
    await advance(hass, THROTTLE)
    assert sim.writes == [2300]
    await quirk.async_stop()


async def test_a_change_that_went_back_is_not_written(hass: HomeAssistant) -> None:
    quirk, sim, runtime = await make_quirk(hass, 21.0)
    sim.clear()
    set_temperature(hass, runtime, 22.0)
    await flush()
    set_temperature(hass, runtime, 21.02)
    await flush()
    await advance(hass, THROTTLE)
    assert sim.writes == []
    await quirk.async_stop()


async def test_refresh_every_25_minutes(hass: HomeAssistant) -> None:
    quirk, sim, _ = await make_quirk(hass, 21.0)
    assert sim.writes == [2100]
    sim.clear()
    await advance(hass, REFRESH_INTERVAL - 1)
    assert sim.writes == []
    await advance(hass, REFRESH)
    assert sim.writes == [2100]
    sim.clear()
    await advance(hass, REFRESH)  # and again, the timer is armed again
    assert sim.writes == [2100]
    await quirk.async_stop()


async def test_a_write_restarts_the_refresh_delay(hass: HomeAssistant) -> None:
    quirk, sim, runtime = await make_quirk(hass, 21.0)
    await advance(hass, THROTTLE)
    sim.clear()
    set_temperature(hass, runtime, 22.0)
    await flush()
    assert sim.writes == [2200]
    sim.clear()
    await advance(hass, REFRESH)
    assert sim.writes == [2200]
    await quirk.async_stop()


async def test_refresh_writes_the_current_temperature(hass: HomeAssistant) -> None:
    """A change smaller than 0.1 °C is picked up by the refresh."""
    quirk, sim, runtime = await make_quirk(hass, 21.0)
    sim.clear()
    set_temperature(hass, runtime, 21.06)
    await flush()
    assert sim.writes == []
    await advance(hass, REFRESH)
    assert sim.writes == [2106]
    await quirk.async_stop()


# ---------------------------------------------------------------------------
# Reset by the valve
# ---------------------------------------------------------------------------
async def test_reset_to_minus_8000_writes_the_temperature(hass: HomeAssistant) -> None:
    quirk, sim, _ = await make_quirk(hass, 21.34)
    assert sim.writes == [2134]
    sim.clear()
    hass.states.async_set(EXTERNAL, "-8000")  # the valve forgot it, within the 5 minutes
    await flush()
    assert sim.writes == [2134]
    await quirk.async_stop()


async def test_reset_with_other_representations(hass: HomeAssistant) -> None:
    quirk, sim, _ = await make_quirk(hass, 21.0)
    sim.clear()
    hass.states.async_set(EXTERNAL, "-8000.0")
    await flush()
    assert sim.writes == [2100]
    await quirk.async_stop()


async def test_reset_with_unknown_temperature_writes_nothing(hass: HomeAssistant) -> None:
    quirk, sim, runtime = await make_quirk(hass, 21.0)
    sim.clear()
    set_temperature(hass, runtime, None)
    hass.states.async_set(EXTERNAL, "-8000")
    await flush()
    assert sim.writes == []
    assert sim.others == []
    # Written once the temperature is known, 5 minutes after the first write at most.
    set_temperature(hass, runtime, 20.0)
    await advance(hass, THROTTLE)
    assert sim.writes == [2000]
    await quirk.async_stop()


async def test_value_of_the_valve_other_than_a_reset_is_ignored(hass: HomeAssistant) -> None:
    quirk, sim, _ = await make_quirk(hass, 21.0)
    sim.clear()
    hass.states.async_set(EXTERNAL, "1800")
    hass.states.async_set(EXTERNAL, "unavailable")
    await flush()
    assert sim.writes == []
    await quirk.async_stop()


async def test_a_reset_is_written_once(hass: HomeAssistant) -> None:
    """A state that stays at -8000 (attribute change only) does not write again."""
    quirk, sim, _ = await make_quirk(hass, 21.0)
    sim.clear()
    hass.services.async_remove("number", "set_value")

    async def silent(call: ServiceCall) -> None:
        sim.writes.append(call.data["value"])

    hass.services.async_register("number", "set_value", silent)
    hass.states.async_set(EXTERNAL, "-8000")
    await flush()
    hass.states.async_set(EXTERNAL, "-8000", {"last_seen": "now"})
    await flush()
    assert sim.writes == [2100]
    await quirk.async_stop()


# ---------------------------------------------------------------------------
# Writes, failures and lifecycle
# ---------------------------------------------------------------------------
async def test_only_the_external_sensor_is_written(hass: HomeAssistant) -> None:
    """No position, setpoint, preset or hvac mode is written, only the external sensor entity."""
    quirk, sim, runtime = await make_quirk(hass, 21.0)
    for temperature in (22.0, 18.0, None, 20.5):
        set_temperature(hass, runtime, temperature)
        hass.states.async_set(EXTERNAL, "-8000")
        await advance(hass, THROTTLE)
    await advance(hass, REFRESH)
    assert sim.writes
    assert sim.others == []
    await quirk.async_stop()


async def test_a_failed_write_is_retried_after_the_delay(hass: HomeAssistant) -> None:
    sim = AllySim(hass)
    calls: list[int] = []

    async def failing(call: ServiceCall) -> None:
        calls.append(call.data["value"])
        if len(calls) == 1:
            raise ValueError("refused")
        hass.states.async_set(EXTERNAL, str(call.data["value"]))

    hass.services.async_register("number", "set_value", failing)
    runtime = FakeRuntime(hass)
    set_temperature(hass, runtime, 21.0)
    quirk = DanfossAllyQuirk(hass, runtime, CLIMATE, ENTITIES, {})
    await quirk.async_start()
    await flush()
    assert calls == [2100]
    set_temperature(hass, runtime, 21.02)  # under 0.1 °C, but the first write failed
    await flush()
    assert calls == [2100]  # still within the 5 minutes
    await advance(hass, THROTTLE)
    assert calls == [2100, 2102]
    assert sim.writes == []
    await quirk.async_stop()


async def test_a_failed_write_forgets_the_last_value(hass: HomeAssistant) -> None:
    """After a write that succeeded, a failed one makes a change under 0.1 °C from the old value written."""
    sim = AllySim(hass)
    calls: list[int] = []
    fail = False

    async def flaky(call: ServiceCall) -> None:
        calls.append(call.data["value"])
        if fail:
            raise ValueError("refused")
        hass.states.async_set(EXTERNAL, str(call.data["value"]))

    hass.services.async_register("number", "set_value", flaky)
    runtime = FakeRuntime(hass)
    set_temperature(hass, runtime, 21.0)
    quirk = DanfossAllyQuirk(hass, runtime, CLIMATE, ENTITIES, {})
    await quirk.async_start()
    await flush()
    assert calls == [2100]  # written
    await advance(hass, THROTTLE)
    fail = True
    set_temperature(hass, runtime, 21.5)
    await flush()
    assert calls == [2100, 2150]  # failed
    fail = False
    set_temperature(hass, runtime, 21.02)  # 0.02 °C from the value last written (2100), but that write failed
    await flush()
    assert calls == [2100, 2150]  # still within the 5 minutes
    await advance(hass, THROTTLE)
    assert calls == [2100, 2150, 2102]
    assert sim.writes == []
    await quirk.async_stop()


async def test_writes_do_not_overlap(hass: HomeAssistant) -> None:
    """A reset during a write waits for it: one call at a time, the latest value written last."""
    AllySim(hass)
    calls: list[int] = []
    running = 0
    overlap = 0
    release = asyncio.Event()

    async def slow(call: ServiceCall) -> None:
        nonlocal running, overlap
        running += 1
        overlap = max(overlap, running)
        calls.append(call.data["value"])
        await release.wait()
        running -= 1
        hass.states.async_set(EXTERNAL, str(call.data["value"]))

    hass.services.async_remove("number", "set_value")
    hass.services.async_register("number", "set_value", slow)
    runtime = FakeRuntime(hass)
    set_temperature(hass, runtime, 21.0)
    quirk = DanfossAllyQuirk(hass, runtime, CLIMATE, ENTITIES, {})
    await quirk.async_start()
    await flush()
    assert calls == [2100]  # in flight
    set_temperature(hass, runtime, 22.0)
    hass.states.async_set(EXTERNAL, "1800")
    hass.states.async_set(EXTERNAL, "-8000")  # the valve forgot it: a write that skips the 5 minutes
    await flush()
    assert calls == [2100]  # waits for the first one
    release.set()
    await flush()
    assert calls == [2100, 2200]
    assert overlap == 1
    assert quirk._last_value == 2200  # pylint: disable=protected-access
    await quirk.async_stop()


async def test_an_unavailable_valve_is_warned_once_per_unavailable_period(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    quirk, sim, _ = await make_quirk(hass, 21.0)
    sim.clear()
    caplog.set_level(logging.DEBUG)

    def warnings() -> list[str]:
        return [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING and "unavailable" in r.getMessage()]

    hass.states.async_set(EXTERNAL, "unavailable")
    await advance(hass, REFRESH)  # refresh: skipped
    await advance(hass, REFRESH)  # and again
    await advance(hass, REFRESH)
    assert sim.writes == []
    assert len(warnings()) == 1
    assert EXTERNAL in warnings()[0]
    hass.states.async_set(EXTERNAL, "-8000")  # back: the write is done
    await advance(hass, THROTTLE)
    assert sim.writes == [2100]
    assert len(warnings()) == 1
    hass.states.async_set(EXTERNAL, "unavailable")  # lost again: a new period
    await advance(hass, REFRESH)
    await advance(hass, REFRESH)
    assert len(warnings()) == 2
    await quirk.async_stop()


async def test_an_unavailable_valve_is_not_written_and_is_written_when_back(hass: HomeAssistant) -> None:
    """Home Assistant drops an unavailable entity silently, so the quirk must not count it as written."""
    sim = AllySim(hass)
    hass.states.async_set(EXTERNAL, "unavailable")
    runtime = FakeRuntime(hass)
    set_temperature(hass, runtime, 21.0)
    quirk = DanfossAllyQuirk(hass, runtime, CLIMATE, ENTITIES, {})
    await quirk.async_start()
    await flush()
    assert sim.writes == []  # nothing sent at startup
    hass.states.async_set(EXTERNAL, "-8000")  # back: the write that was skipped is done after the 5 minutes
    await advance(hass, THROTTLE)
    assert sim.writes == [2100]
    await quirk.async_stop()


async def test_an_unavailable_valve_does_not_hide_a_change(hass: HomeAssistant) -> None:
    quirk, sim, runtime = await make_quirk(hass, 21.0)
    assert sim.writes == [2100]
    sim.clear()
    hass.states.async_set(EXTERNAL, "unavailable")
    set_temperature(hass, runtime, 22.0)
    await advance(hass, THROTTLE)
    assert sim.writes == []  # skipped, not marked as written
    set_temperature(hass, runtime, 22.05)  # still 1 °C from the last value really written
    await advance(hass, THROTTLE)
    assert sim.writes == []
    hass.states.async_set(EXTERNAL, "1800")  # back with an old value
    await advance(hass, THROTTLE)
    assert sim.writes == [2205]
    await quirk.async_stop()


async def test_a_valve_back_with_nothing_to_write_is_not_written(hass: HomeAssistant) -> None:
    quirk, sim, _ = await make_quirk(hass, 21.0)
    sim.clear()
    hass.states.async_set(EXTERNAL, "unavailable")
    hass.states.async_set(EXTERNAL, "2100")
    await advance(hass, THROTTLE)
    assert sim.writes == []
    await quirk.async_stop()


async def test_an_unavailable_valve_is_written_again_at_the_refresh(hass: HomeAssistant) -> None:
    quirk, sim, _ = await make_quirk(hass, 21.0)
    sim.clear()
    hass.states.async_set(EXTERNAL, "unavailable")
    await advance(hass, REFRESH)
    assert sim.writes == []
    hass.states.async_set(EXTERNAL, "2100")  # back, and the refresh was skipped
    await advance(hass, THROTTLE)
    assert sim.writes == [2100]
    await quirk.async_stop()


async def test_a_valve_with_no_state_is_not_written(hass: HomeAssistant) -> None:
    sim = AllySim(hass)
    hass.states.async_remove(EXTERNAL)
    runtime = FakeRuntime(hass)
    set_temperature(hass, runtime, 21.0)
    quirk = DanfossAllyQuirk(hass, runtime, CLIMATE, ENTITIES, {})
    await quirk.async_start()
    await flush()
    assert sim.writes == []
    await quirk.async_stop()


async def test_a_valve_with_an_unknown_state_is_written(hass: HomeAssistant) -> None:
    """Home Assistant calls the service on an unknown entity: only unavailable is dropped."""
    sim = AllySim(hass)
    hass.states.async_set(EXTERNAL, "unknown")
    runtime = FakeRuntime(hass)
    set_temperature(hass, runtime, 21.0)
    quirk = DanfossAllyQuirk(hass, runtime, CLIMATE, ENTITIES, {})
    await quirk.async_start()
    await flush()
    assert sim.writes == [2100]
    await quirk.async_stop()


async def test_a_superseded_quirk_writes_nothing(hass: HomeAssistant) -> None:
    quirk, sim, _ = await make_quirk(hass, 21.0, start=False)
    quirk.superseded = True
    await quirk.async_start()
    await flush()
    assert sim.writes == []
    await quirk.async_stop()


async def test_stop_cancels_the_timers(hass: HomeAssistant) -> None:
    quirk, sim, runtime = await make_quirk(hass, 21.0)
    sim.clear()
    await quirk.async_stop()
    set_temperature(hass, runtime, 25.0)
    hass.states.async_set(EXTERNAL, "-8000")
    await advance(hass, REFRESH)
    assert sim.writes == []


async def test_nothing_is_written_before_home_assistant_runs(hass: HomeAssistant) -> None:
    sim = AllySim(hass)
    runtime = FakeRuntime(hass)
    set_temperature(hass, runtime, 21.0)
    quirk = DanfossAllyQuirk(hass, runtime, CLIMATE, ENTITIES, {})
    hass.set_state(CoreState.not_running)
    await quirk.async_start()
    await flush()
    assert sim.writes == []
    await hass.async_start()
    await flush()
    assert sim.writes == [2100]
    await quirk.async_stop()


# ---------------------------------------------------------------------------
# Repair
# ---------------------------------------------------------------------------
async def test_repair_when_the_synchronization_is_enabled(hass: HomeAssistant) -> None:
    quirk, sim, _ = await make_quirk(
        hass, 21.0, entry_infos=vtherm_entry_infos(sync_device_internal_temp=True)
    )
    issues = quirk.check_configuration()
    assert [issue.key for issue in issues] == ["sync_device_internal_temp"]
    # The quirk still writes the scaled value and never the unscaled one.
    assert sim.writes == [2100]
    await quirk.async_stop()


async def test_no_repair_when_the_synchronization_is_disabled(hass: HomeAssistant) -> None:
    quirk, _, _ = await make_quirk(hass, 21.0)
    assert quirk.check_configuration() == []
    await quirk.async_stop()


def test_the_repair_has_a_translation() -> None:
    import json
    from pathlib import Path

    base = Path(__file__).parents[2] / "custom_components" / "vtherm_quirks" / "translations"
    for language in ("en", "fr", "de"):
        data = json.loads((base / f"{language}.json").read_text(encoding="utf-8"))
        assert "sync_device_internal_temp" in data["issues"]
        assert "danfoss_ally" in data["selector"]["quirk"]["options"]
        for flow in ("config", "options"):
            fields = data[flow]["step"]["entities"]
            assert "external_measured_room_sensor" in fields["data"]
            assert "external_measured_room_sensor" in fields["data_description"]

