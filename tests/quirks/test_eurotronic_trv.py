"""Tests of the Eurotronic Spirit / Comet Zigbee quirk."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import MockConfigEntry
from vtherm_api import ValveCommand, ValveCommandCause

from custom_components.vtherm_quirks.quirks import detect_quirk
from custom_components.vtherm_quirks.quirks.eurotronic_trv import (
    COMMAND_GAP,
    COMMAND_SETTLE_DELAY,
    COMMAND_WINDOW,
    MAX_COMMAND_WRITES,
    MAX_CORRECTIONS,
    RESEND_DELAY,
    SIGNATURE_MAX,
    SIGNATURE_WINDOW,
    EurotronicTrvQuirk,
)

from ..common import (
    CLIMATE,
    VTHERM_ENTITY_ID,
    VTHERM_ENTRY_ID,
    FakeRuntime,
    advance,
    flush,
    vtherm_entry_infos,
)

TRV_MODE = "select.spirit_trv_mode"
VALVE_POSITION = "number.spirit_valve_position"
ENTITIES = {"trv_mode": TRV_MODE, "valve_position": VALVE_POSITION}


def spirit_infos(**overrides: Any) -> dict[str, Any]:
    infos = vtherm_entry_infos(opening_degree_entity_ids=[VALVE_POSITION])
    infos.update(overrides)
    return infos


NO_VALVE = {"auto_regulation_mode": "auto_regulation_slow", "opening_degree_entity_ids": []}


def valve_infos(**overrides: Any) -> dict[str, Any]:
    """An over_valve VTherm whose underlying is the valve_position of the device."""
    infos = vtherm_entry_infos(
        thermostat_type="thermostat_over_valve",
        underlying_entity_ids=[VALVE_POSITION],
        opening_degree_entity_ids=[],
    )
    infos.pop("auto_regulation_mode")
    infos.update(overrides)
    return infos


class SpiritSim:
    """A simulated Spirit, or a Comet with ``comet=True``.

    The Comet couples system_mode and trv_mode (observed on one device): a hvac_mode
    ``heat`` or ``off`` sets trv_mode 2, trv_mode 1 sets the climate to ``auto``. Its
    reaction to ``auto`` is not known: H1 keeps trv_mode, H2 sets it to 2.
    """

    def __init__(self, hass: HomeAssistant, comet: bool = False, hypothesis: str = "H1") -> None:
        self.hass = hass
        self.comet = comet
        self.hypothesis = hypothesis
        self.calls: list[tuple] = []
        # hvac_mode received and trv_mode written, in the order the device sees them.
        self.events: list[tuple[str, str]] = []
        self.fail = False

    def setup(
        self,
        mode: str = "1",
        position: str = "0",
        max_position: float = 255,
        vtherm: str | None = "heat",
        hvac: str = "heat",
    ) -> SpiritSim:
        self.hass.states.async_set(CLIMATE, hvac, {"temperature": 20.0})
        self.hass.states.async_set(TRV_MODE, mode, {"options": ["1", "2"]})
        self.hass.states.async_set(VALVE_POSITION, position, {"min": 0, "max": max_position})
        if vtherm is not None:
            self.hass.states.async_set(VTHERM_ENTITY_ID, vtherm)

        async def select_option(call: ServiceCall) -> None:
            self.calls.append(("mode", call.data["option"]))
            self.events.append(("mode", call.data["option"]))
            if self.fail:
                raise ValueError("refused")
            self.device_sets(call.data["option"])
            if self.comet and call.data["option"] == "1":
                self.set_hvac("auto")

        async def set_value(call: ServiceCall) -> None:
            self.calls.append(("position", call.data["value"]))

        async def set_hvac_mode(call: ServiceCall) -> None:
            self.calls.append(("climate", call.data["hvac_mode"]))

        self.hass.services.async_register("select", "select_option", select_option)
        self.hass.services.async_register("number", "set_value", set_value)
        self.hass.services.async_register("climate", "set_hvac_mode", set_hvac_mode)
        return self

    def device_sets(self, mode: str) -> None:
        """The device (or something else) changes the select."""
        self.hass.states.async_set(TRV_MODE, mode, {"options": ["1", "2"]})

    def set_hvac(self, hvac: str) -> None:
        self.hass.states.async_set(CLIMATE, hvac, {"temperature": 20.0})

    @property
    def hvac(self) -> str:
        return self.hass.states.get(CLIMATE).state

    @property
    def mode(self) -> str:
        return self.hass.states.get(TRV_MODE).state

    def receives(self, hvac: str) -> None:
        """The device takes a hvac_mode sent by VTherm."""
        self.events.append(("hvac", hvac))
        self.set_hvac(hvac)
        if self.comet and (hvac in ("heat", "off") or (hvac == "auto" and self.hypothesis == "H2")):
            self.device_sets("2")

    @property
    def mode_writes(self) -> list[str]:
        return [value for kind, value in self.calls if kind == "mode"]

    @property
    def climate_calls(self) -> list[tuple]:
        return [call for call in self.calls if call[0] == "climate"]


class Clock:
    """Fake time of the quirk: its ``_now`` and its sleeps."""

    def __init__(self) -> None:
        self.value = 1000.0
        self._sleepers: list[tuple[float, asyncio.Future[None]]] = []

    def __call__(self) -> float:
        return self.value

    def pass_delay(self) -> None:
        self.value += RESEND_DELAY + 1

    async def sleep(self, seconds: float) -> None:
        future: asyncio.Future[None] = asyncio.get_running_loop().create_future()
        self._sleepers.append((self.value + seconds, future))
        await future

    async def elapse(self, seconds: float) -> None:
        """Move the time on, waking each sleeper at its due time, in order."""
        target = self.value + seconds
        await flush()
        while True:
            due = sorted(
                (item for item in self._sleepers if item[0] <= target and not item[1].done()),
                key=lambda item: item[0],
            )
            if not due:
                break
            when, future = due[0]
            self.value = max(self.value, when)
            future.set_result(None)
            await flush()
        self._sleepers = [item for item in self._sleepers if not item[1].done()]
        self.value = target
        await flush()


def make_quirk(
    hass: HomeAssistant,
    entry_infos: dict | None = None,
    entities: dict | None = None,
    underlying: str = CLIMATE,
) -> tuple[EurotronicTrvQuirk, Clock]:
    runtime = FakeRuntime(hass, entry_infos if entry_infos is not None else spirit_infos())
    quirk = EurotronicTrvQuirk(hass, runtime, underlying, dict(entities or ENTITIES), {})
    clock = Clock()
    quirk._now = clock  # type: ignore[method-assign]
    quirk.async_sleep = clock.sleep  # type: ignore[method-assign]
    return quirk, clock


def command(
    opening: int, cause: ValveCommandCause = ValveCommandCause.REGULATION, hvac: str = "heat"
) -> ValveCommand:
    return ValveCommand(
        climate_entity_id=CLIMATE,
        opening_degree_entity_id=VALVE_POSITION,
        closing_degree_entity_id=None,
        percent_open=opening,
        opening_degree=opening,
        closing_degree=None,
        hvac_mode=hvac,
        cause=cause,
    )


def make_device(
    hass: HomeAssistant,
    manufacturer: str | None = "Eurotronic",
    model: str | None = "Spirit Zigbee wireless heater thermostat",
    model_id: str | None = "SPZB0001",
    domain: str = "mqtt",
) -> dr.DeviceEntry:
    config_entry = MockConfigEntry(domain=domain)
    config_entry.add_to_hass(hass)
    return dr.async_get(hass).async_get_or_create(
        config_entry_id=config_entry.entry_id,
        identifiers={(domain, "0x0015bc001b02")},
        manufacturer=manufacturer,
        model=model,
        model_id=model_id,
    )


# ---------------------------------------------------------------------------
# Detection and configuration
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "model,model_id",
    [
        ("Spirit Zigbee wireless heater thermostat", "SPZB0001"),
        ("Spirit Zigbee wireless heater thermostat (SPZB0001)", None),
        ("Comet Zigbee wireless heater thermostat (COZB0001)", None),
        ("Comet Zigbee wireless heater thermostat", "COZB0001"),
        ("Comet Zigbee wireless heater thermostat (COZB0001)", "SPZB0001"),  # the Comet reports SPZB0001
    ],
)
async def test_match_device(hass: HomeAssistant, model, model_id) -> None:
    device = make_device(hass, model=model, model_id=model_id)
    assert EurotronicTrvQuirk.match_device(device)
    assert detect_quirk(device, spirit_infos()) is EurotronicTrvQuirk
    assert detect_quirk(device, spirit_infos(**NO_VALVE)) is EurotronicTrvQuirk


@pytest.mark.parametrize(
    "manufacturer,model,model_id,domain",
    [
        ("Eurotronic", "SPZB0001", None, "zha"),  # ZHA exposes neither entity
        ("Eurotronic", "COZB0001", None, "zha"),
        ("Eurotronic", "Spirit Z-Wave", None, "mqtt"),
        ("SONOFF", "COZB0001", None, "mqtt"),
        ("SONOFF", "TRVZB", "SPZB0001", "mqtt"),
        (None, None, None, "mqtt"),
    ],
)
async def test_match_device_rejects(hass: HomeAssistant, manufacturer, model, model_id, domain) -> None:
    device = make_device(hass, manufacturer, model, model_id, domain)
    assert not EurotronicTrvQuirk.match_device(device)


async def test_discover_entities(hass: HomeAssistant) -> None:
    device = make_device(hass)
    config_entry_id = device.config_entry_id
    registry = er.async_get(hass)

    def register(domain: str, name: str, **kwargs: Any) -> str:
        return registry.async_get_or_create(
            domain,
            "mqtt",
            f"0x0015bc001b02_{name}_zigbee2mqtt",
            config_entry=hass.config_entries.async_get_entry(config_entry_id),
            device_id=device.id,
            suggested_object_id=f"spirit_{name}",
            **kwargs,
        ).entity_id

    mode = register("select", "trv_mode")
    position = register("number", "valve_position", disabled_by=er.RegistryEntryDisabler.USER)
    register("number", "local_temperature_calibration")
    assert EurotronicTrvQuirk.discover_entities(hass, device) == {
        "trv_mode": mode,
        "valve_position": position,
    }


def test_roles_and_options() -> None:
    roles = {role.key: role for role in EurotronicTrvQuirk.entity_roles()}
    assert {key: role.required for key, role in roles.items()} == {
        "trv_mode": True,
        "valve_position": False,
    }
    assert EurotronicTrvQuirk.resolve_options({}) == {}


# ---------------------------------------------------------------------------
# Startup and hooks
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "infos,initial,vtherm,expected",
    [
        (spirit_infos(), "2", "heat", ["1"]),
        (spirit_infos(), "unknown", "heat", ["1"]),
        (spirit_infos(), "1", "heat", []),
        (spirit_infos(**NO_VALVE), "1", "heat", ["2"]),
        (spirit_infos(**NO_VALVE), "2", "heat", []),
        # VTherm off, or its state not known yet: nothing is written.
        (spirit_infos(), "2", "off", []),
        (spirit_infos(), "2", None, []),
        (spirit_infos(), "2", "unavailable", []),
        (spirit_infos(**NO_VALVE), "1", "off", []),
    ],
)
async def test_startup(
    hass: HomeAssistant, infos, initial: str, vtherm: str | None, expected: list[str]
) -> None:
    sim = SpiritSim(hass).setup(mode=initial, vtherm=vtherm)
    quirk, _ = make_quirk(hass, infos)
    await quirk.async_start()
    await flush()
    assert [value for kind, value in sim.calls if kind == "mode"] == expected


async def test_comet_gets_the_same_mode_control(hass: HomeAssistant) -> None:
    device = make_device(hass, model="Comet Zigbee wireless heater thermostat (COZB0001)", model_id=None)
    assert detect_quirk(device, spirit_infos()) is EurotronicTrvQuirk
    sim = SpiritSim(hass).setup(mode="2")
    quirk, _ = make_quirk(hass)
    await quirk.async_start()
    await flush()
    assert [value for kind, value in sim.calls if kind == "mode"] == ["1"]


async def test_leaving_off_rewrites_the_mode(hass: HomeAssistant) -> None:
    sim = SpiritSim(hass).setup(mode="1")
    quirk, _ = make_quirk(hass)
    await quirk.async_start()
    await quirk.async_before_underlying_hvac_mode(CLIMATE, "off", "heat", None)
    await flush()
    assert sim.calls == []
    # VTherm writes its entity state at the end of its cycle: still off at both hooks.
    hass.states.async_set(VTHERM_ENTITY_ID, "off")
    sim.set_hvac("off")
    await quirk.async_before_underlying_hvac_mode(CLIMATE, "heat", "off", None)
    await flush()
    assert sim.calls == []  # nothing before the hvac_mode is sent
    await quirk.async_after_valve_command(command(70))
    await flush()
    assert sim.calls == [("mode", "1"), ("position", 70)]
    await quirk.async_after_valve_command(command(80))
    await flush()
    assert sim.calls == [("mode", "1"), ("position", 70)]  # only the first one


async def test_leaving_off_waits_for_a_valve_command_of_heat(hass: HomeAssistant) -> None:
    """A closing command of off does not take the pending write; off again drops it."""
    sim = SpiritSim(hass).setup(mode="2", vtherm="off", hvac="off")
    quirk, clock = make_quirk(hass)
    await quirk.async_before_underlying_hvac_mode(CLIMATE, "heat", "off", None)
    await quirk.async_after_valve_command(command(0, ValveCommandCause.TURN_OFF, hvac="off"))
    await flush()
    assert sim.calls == []
    await quirk.async_before_underlying_hvac_mode(CLIMATE, "off", "heat", None)
    await quirk.async_after_valve_command(command(40, hvac="heat"))
    await clock.elapse(COMMAND_GAP)
    assert sim.calls == []


async def test_leaving_off_without_direct_valve(hass: HomeAssistant) -> None:
    """No valve command without direct valve control: mode 2 is written in the hook."""
    sim = SpiritSim(hass).setup(mode="1", vtherm="off", hvac="off")
    quirk, _ = make_quirk(hass, spirit_infos(**NO_VALVE))
    await quirk.async_before_underlying_hvac_mode(CLIMATE, "heat", "off", None)
    await flush()
    assert sim.calls == [("mode", "2")]


async def test_valve_command(hass: HomeAssistant) -> None:
    """A regulation command checks the mode, repair and startup write it again."""
    sim = SpiritSim(hass).setup(mode="1")
    quirk, _ = make_quirk(hass)
    await quirk.async_start()
    await quirk.async_after_valve_command(command(120))
    await flush()
    assert sim.calls == []
    await quirk.async_after_valve_command(command(120, ValveCommandCause.REPAIR))
    await flush()
    assert sim.calls == [("mode", "1"), ("position", 120)]


async def test_recalibration_command_is_ignored(hass: HomeAssistant) -> None:
    """The forced strokes of the recalibration write nothing and are not remembered."""
    sim = SpiritSim(hass).setup(mode="2")
    quirk, _ = make_quirk(hass)
    await quirk.async_after_valve_command(command(100, ValveCommandCause.RECALIBRATION))
    await flush()
    assert sim.calls == []
    assert quirk._last_opening is None


async def test_valve_command_corrects_the_mode(hass: HomeAssistant) -> None:
    """A device found in mode 2 at a valve command is put back in 1 with the opening."""
    sim = SpiritSim(hass).setup(mode="2")
    quirk, _ = make_quirk(hass)  # not started: no watcher, no startup check
    await quirk.async_after_valve_command(command(80))
    await flush()
    assert sim.calls == [("mode", "1"), ("position", 80)]


# ---------------------------------------------------------------------------
# Watcher
# ---------------------------------------------------------------------------
async def test_watcher_corrects_and_reapplies_opening(hass: HomeAssistant) -> None:
    sim = SpiritSim(hass).setup(mode="1")
    quirk, _ = make_quirk(hass)
    await quirk.async_start()
    await quirk.async_after_valve_command(command(90))
    await flush()
    sim.device_sets("2")
    await flush()
    assert sim.calls == [("mode", "1"), ("position", 90)]


async def test_watcher_waits_resend_delay(hass: HomeAssistant) -> None:
    sim = SpiritSim(hass).setup(mode="1")
    quirk, clock = make_quirk(hass)
    await quirk.async_start()
    sim.device_sets("2")
    await flush()
    sim.device_sets("1")
    sim.device_sets("2")
    await flush()
    assert sim.calls == [("mode", "1")]
    clock.pass_delay()
    sim.device_sets("1")
    sim.device_sets("2")
    await flush()
    assert sim.calls == [("mode", "1"), ("mode", "1")]


async def test_watcher_stops_after_max_corrections(hass: HomeAssistant) -> None:
    sim = SpiritSim(hass).setup(mode="1")
    quirk, clock = make_quirk(hass)
    await quirk.async_start()
    for _ in range(MAX_CORRECTIONS):
        clock.pass_delay()
        sim.device_sets("2")
        await flush()
    assert sim.calls == [("mode", "1")] * MAX_CORRECTIONS
    clock.pass_delay()
    sim.device_sets("2")
    await flush()
    assert len(sim.calls) == MAX_CORRECTIONS
    issues = {issue.key: issue for issue in quirk.check_configuration()}
    assert issues["trv_mode_keeps_changing"].placeholders == {"mode": "1", "current": "2"}

    # Leaving OFF starts again, at the first valve command.
    await quirk.async_before_underlying_hvac_mode(CLIMATE, "heat", "off", None)
    await flush()
    assert "trv_mode_keeps_changing" not in [i.key for i in quirk.check_configuration()]
    assert len(sim.calls) == MAX_CORRECTIONS
    await quirk.async_after_valve_command(command(60))
    await flush()
    assert sim.calls[-2:] == [("mode", "1"), ("position", 60)]


async def test_unavailable_select(hass: HomeAssistant) -> None:
    sim = SpiritSim(hass).setup(mode="unavailable")
    quirk, _ = make_quirk(hass)
    await quirk.async_start()
    await quirk.async_after_valve_command(command(50, ValveCommandCause.REPAIR))
    await flush()
    assert sim.calls == []


async def test_service_error_no_reapply(hass: HomeAssistant) -> None:
    sim = SpiritSim(hass).setup(mode="2")
    sim.fail = True
    quirk, _ = make_quirk(hass)
    quirk._last_opening = 50
    await quirk.async_start()
    await flush()
    assert sim.calls == [("mode", "1")]


async def test_stop_during_write(hass: HomeAssistant) -> None:
    SpiritSim(hass).setup(mode="2")
    quirk, _ = make_quirk(hass)
    await quirk.async_start()
    await quirk.async_stop()
    await flush()


# ---------------------------------------------------------------------------
# Repairs
# ---------------------------------------------------------------------------
async def test_check_configuration_ok(hass: HomeAssistant) -> None:
    SpiritSim(hass).setup()
    quirk, _ = make_quirk(hass)
    assert quirk.check_configuration() == []


async def test_check_configuration_vtherm_settings(hass: HomeAssistant) -> None:
    SpiritSim(hass).setup()
    quirk, _ = make_quirk(
        hass,
        spirit_infos(
            opening_degree_entity_ids=["number.other"],
            closing_degree_entity_ids=["number.closing"],
        ),
    )
    keys = sorted(issue.key for issue in quirk.check_configuration())
    assert keys == ["closing_entity_not_supported", "opening_entity_mismatch"]
    # Without direct valve control, nothing is checked on the valve.
    quirk, _ = make_quirk(hass, spirit_infos(**NO_VALVE))
    assert quirk.check_configuration() == []


async def test_check_configuration_disabled(hass: HomeAssistant) -> None:
    SpiritSim(hass).setup()
    registry = er.async_get(hass)
    config_entry = MockConfigEntry(domain="mqtt")
    config_entry.add_to_hass(hass)
    entry = registry.async_get_or_create(
        "select", "mqtt", "x_trv_mode_z2m", config_entry=config_entry,
        suggested_object_id="spirit_mode", disabled_by=er.RegistryEntryDisabler.USER,
    )
    quirk, _ = make_quirk(hass, entities={"trv_mode": entry.entity_id, "valve_position": VALVE_POSITION})
    issues = quirk.check_configuration()
    assert [(i.key, dict(i.placeholders)) for i in issues] == [
        ("entity_disabled", {"entity": entry.entity_id})
    ]


async def test_scale_from_vtherm_attribute(hass: HomeAssistant) -> None:
    SpiritSim(hass).setup()
    quirk, _ = make_quirk(hass)
    hass.states.async_set(
        VTHERM_ENTITY_ID,
        "heat",
        {"vtherm_over_climate_valve": {"underlying_valves": {VALVE_POSITION: {"max_opening_degree": 100}}}},
    )
    issues = {issue.key: issue for issue in quirk.check_configuration()}
    assert issues["valve_scale_percent"].placeholders == {"max": "255", "entity": VALVE_POSITION}
    hass.states.async_set(
        VTHERM_ENTITY_ID,
        "heat",
        {"vtherm_over_climate_valve": {"underlying_valves": {VALVE_POSITION: {"max_opening_degree": 255}}}},
    )
    assert quirk.check_configuration() == []


async def test_scale_from_commands(hass: HomeAssistant) -> None:
    SpiritSim(hass).setup()
    quirk, _ = make_quirk(hass)
    await quirk.async_after_valve_command(command(100))
    assert [i.key for i in quirk.check_configuration()] == ["valve_scale_percent"]
    await quirk.async_after_valve_command(command(255))
    assert quirk.check_configuration() == []


async def test_no_scale_issue_for_a_percent_entity(hass: HomeAssistant) -> None:
    SpiritSim(hass).setup(max_position=100)
    quirk, _ = make_quirk(hass)
    await quirk.async_after_valve_command(command(100))
    assert quirk.check_configuration() == []


# ---------------------------------------------------------------------------
# over_valve
# ---------------------------------------------------------------------------
def make_valve_quirk(hass: HomeAssistant, **overrides: Any) -> tuple[EurotronicTrvQuirk, Clock]:
    return make_quirk(hass, valve_infos(**overrides), underlying=VALVE_POSITION)


@pytest.mark.parametrize(
    "regulation", [None, "auto_regulation_none", "auto_regulation_slow", "auto_regulation_valve"]
)
async def test_over_valve_wants_mode_1(hass: HomeAssistant, regulation: str | None) -> None:
    """over_valve only writes valve_position: the mode is 1 whatever the regulation."""
    overrides = {} if regulation is None else {"auto_regulation_mode": regulation}
    quirk, _ = make_valve_quirk(hass, **overrides)
    assert quirk._wanted_mode() == "1"


async def test_over_valve_startup_in_mode_2(hass: HomeAssistant) -> None:
    """At startup the mode goes back to 1 and the current opening is written again."""
    sim = SpiritSim(hass).setup(mode="2", position="40")
    quirk, _ = make_valve_quirk(hass)
    await quirk.async_start()
    await flush()
    assert sim.calls == [("mode", "1"), ("position", 40)]


async def test_over_valve_reset_reported_by_the_select(hass: HomeAssistant) -> None:
    """A reset seen through the reporting is corrected with no command of VTherm."""
    sim = SpiritSim(hass).setup(mode="1", position="65")
    quirk, _ = make_valve_quirk(hass)
    await quirk.async_start()
    await flush()
    assert sim.calls == []
    sim.device_sets("2")
    await flush()
    assert sim.calls == [("mode", "1"), ("position", 65)]


@pytest.mark.parametrize("position", ["unknown", "unavailable"])
async def test_over_valve_no_opening_without_a_number(hass: HomeAssistant, position: str) -> None:
    """Without a numeric state of valve_position, only the mode is written."""
    sim = SpiritSim(hass).setup(mode="2", position=position)
    quirk, _ = make_valve_quirk(hass)
    await quirk.async_start()
    await flush()
    assert sim.calls == [("mode", "1")]


async def test_over_valve_nothing_written_when_off_and_in_mode_1(hass: HomeAssistant) -> None:
    sim = SpiritSim(hass).setup(mode="1", position="0")
    hass.states.async_set(VTHERM_ENTITY_ID, "off")
    quirk, _ = make_valve_quirk(hass)
    await quirk.async_start()
    await flush()
    assert sim.calls == []


async def test_over_valve_stops_after_max_corrections(hass: HomeAssistant) -> None:
    sim = SpiritSim(hass).setup(mode="1", position="30")
    quirk, clock = make_valve_quirk(hass)
    await quirk.async_start()
    for _ in range(MAX_CORRECTIONS):
        clock.pass_delay()
        sim.device_sets("2")
        await flush()
    assert [value for kind, value in sim.calls if kind == "mode"] == ["1"] * MAX_CORRECTIONS
    calls = len(sim.calls)
    clock.pass_delay()
    sim.device_sets("2")
    await flush()
    assert len(sim.calls) == calls
    assert [i.key for i in quirk.check_configuration()] == ["trv_mode_keeps_changing"]


async def test_over_valve_check_configuration(hass: HomeAssistant) -> None:
    """No opening, closing or scale check: the underlying is the opening entity."""
    SpiritSim(hass).setup(max_position=255)
    quirk, _ = make_valve_quirk(hass, closing_degree_entity_ids=["number.closing"])
    assert quirk.check_configuration() == []


async def test_over_valve_check_configuration_disabled(hass: HomeAssistant) -> None:
    """A disabled entity is still reported."""
    SpiritSim(hass).setup()
    config_entry = MockConfigEntry(domain="mqtt")
    config_entry.add_to_hass(hass)
    entry = er.async_get(hass).async_get_or_create(
        "select", "mqtt", "x_trv_mode_z2m", config_entry=config_entry,
        suggested_object_id="spirit_mode", disabled_by=er.RegistryEntryDisabler.USER,
    )
    quirk, _ = make_quirk(
        hass,
        valve_infos(),
        entities={"trv_mode": entry.entity_id, "valve_position": VALVE_POSITION},
        underlying=VALVE_POSITION,
    )
    assert [i.key for i in quirk.check_configuration()] == ["entity_disabled"]


# ---------------------------------------------------------------------------
# No write while VTherm is off (over_climate, both models)
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("comet", [False, True], ids=["spirit", "comet"])
async def test_nothing_written_while_vtherm_is_off(hass: HomeAssistant, comet: bool) -> None:
    sim = SpiritSim(hass, comet=comet).setup(mode="2", vtherm="off", hvac="off")
    quirk, clock = make_quirk(hass)
    await quirk.async_start()  # startup in mode 2
    await quirk.async_after_valve_command(command(0, ValveCommandCause.TURN_OFF, hvac="off"))
    await quirk.async_after_valve_command(command(0, ValveCommandCause.REPAIR, hvac="off"))
    clock.pass_delay()
    sim.device_sets("1")
    sim.device_sets("2")  # reported trv_mode 2
    await clock.elapse(COMMAND_WINDOW + 1)
    assert sim.calls == []
    assert quirk._corrections == []
    assert sim.hvac == "off"

    # Leaving OFF: written at the first valve command, after heat.
    vtherm = VThermSim(hass, quirk, sim)
    await vtherm.send("heat")
    assert sim.events == [("hvac", "heat"), ("mode", "1")]


async def test_over_valve_writes_while_vtherm_is_off(hass: HomeAssistant) -> None:
    """over_valve has no hook when VTherm leaves OFF: the mode is kept on 1 at any time."""
    sim = SpiritSim(hass).setup(mode="2", position="0", vtherm="off")
    quirk, _ = make_valve_quirk(hass)
    await quirk.async_start()
    await flush()
    assert sim.calls == [("mode", "1"), ("position", 0)]


# ---------------------------------------------------------------------------
# Write after a hvac_mode command
# ---------------------------------------------------------------------------
class VThermSim:
    """The part of VTherm that sends hvac_mode to the device.

    ``repair`` is the option repair_incorrect_state, ``plugin`` the plugin Follow
    Device Changes, which adopts at once a mode proposed by the device.
    """

    def __init__(self, hass: HomeAssistant, quirk: EurotronicTrvQuirk, device: SpiritSim) -> None:
        self.hass = hass
        self.quirk = quirk
        self.device = device

    @property
    def mode(self) -> str:
        return self.hass.states.get(VTHERM_ENTITY_ID).state

    async def send(self, mode: str, cause: str | None = None, opening: int = 50) -> None:
        """The hook, the hvac_mode, then a valve command; the entity state at the end."""
        await self.quirk.async_before_underlying_hvac_mode(CLIMATE, mode, self.device.hvac, cause)
        await flush()
        self.device.receives(mode)
        await flush()
        if mode == "off":
            await self.quirk.async_after_valve_command(command(0, ValveCommandCause.TURN_OFF, hvac="off"))
        else:
            await self.quirk.async_after_valve_command(command(opening, hvac=mode))
        await flush()
        self.hass.states.async_set(VTHERM_ENTITY_ID, mode)
        await flush()

    async def repair(self) -> bool:
        if self.mode != "off" and self.device.hvac != self.mode:
            await self.send(self.mode)
            return True
        return False

    async def plugin(self) -> bool:
        if self.device.hvac != self.mode:
            await self.send(self.device.hvac, cause="follow_device_changes")
            return True
        return False


def stuck(quirk: EurotronicTrvQuirk) -> bool:
    return "trv_mode_keeps_changing" in [issue.key for issue in quirk.check_configuration()]


async def start_vtherm(
    hass: HomeAssistant, comet: bool = True, hypothesis: str = "H1", infos: dict | None = None
) -> tuple[EurotronicTrvQuirk, Clock, SpiritSim, VThermSim]:
    """VTherm off, device off in mode 2, quirk started."""
    sim = SpiritSim(hass, comet=comet, hypothesis=hypothesis).setup(mode="2", vtherm="off", hvac="off")
    quirk, clock = make_quirk(hass, infos)
    await quirk.async_start()
    await flush()
    return quirk, clock, sim, VThermSim(hass, quirk, sim)


async def test_comet_leaving_off_order(hass: HomeAssistant) -> None:
    """Leaving OFF: heat first (the Comet goes to 2), then trv_mode 1 (the Comet goes to auto)."""
    quirk, clock, sim, vtherm = await start_vtherm(hass)
    await quirk.async_after_valve_command(command(0, ValveCommandCause.TURN_OFF, hvac="off"))
    await vtherm.send("heat", opening=120)
    assert sim.events == [("hvac", "heat"), ("mode", "1")]
    assert sim.calls == [("mode", "1"), ("position", 120)]
    assert (sim.mode, sim.hvac) == ("1", "auto")
    await clock.elapse(COMMAND_WINDOW + COMMAND_GAP)  # no second write
    assert sim.mode_writes == ["1"]
    assert quirk._corrections == []
    assert sim.climate_calls == []


async def test_comet_after_heat(hass: HomeAssistant) -> None:
    """VTherm on: the Comet goes to 2 on heat; the quirk writes 1 again after the delay."""
    quirk, clock, sim, vtherm = await start_vtherm(hass)
    await vtherm.send("heat", opening=120)
    await clock.elapse(COMMAND_GAP)
    sim.set_hvac("heat")  # a heat seen by the device, for example after a schedule
    sim.calls.clear()
    await vtherm.send("heat", opening=120)
    assert sim.mode == "2"
    assert sim.calls == []  # the report of mode 2 is inside the window
    await clock.elapse(COMMAND_SETTLE_DELAY - 1)
    assert sim.calls == []
    await clock.elapse(1)
    assert sim.calls == [("mode", "1"), ("position", 120)]
    assert (sim.mode, sim.hvac) == ("1", "auto")
    assert quirk._corrections == []
    assert sim.climate_calls == []


async def test_write_after_heat_even_when_the_state_says_1(hass: HomeAssistant) -> None:
    """Without the reporting, Home Assistant still shows 1: written anyway."""
    sim = SpiritSim(hass).setup(mode="1")
    quirk, clock = make_quirk(hass)
    await quirk.async_before_underlying_hvac_mode(CLIMATE, "heat", "heat", None)
    await clock.elapse(COMMAND_SETTLE_DELAY)
    assert sim.mode_writes == ["1"]


async def test_commands_in_a_row_give_one_write(hass: HomeAssistant) -> None:
    sim = SpiritSim(hass).setup(mode="1")
    quirk, clock = make_quirk(hass)
    await quirk.async_before_underlying_hvac_mode(CLIMATE, "heat", "heat", None)
    await clock.elapse(2)
    await quirk.async_before_underlying_hvac_mode(CLIMATE, "heat", "heat", None)
    await clock.elapse(COMMAND_SETTLE_DELAY - 1)
    assert sim.mode_writes == []
    await clock.elapse(1)
    assert sim.mode_writes == ["1"]
    await clock.elapse(60)
    assert sim.mode_writes == ["1"]


@pytest.mark.parametrize(
    "infos,underlying",
    [(spirit_infos(**NO_VALVE), CLIMATE), (valve_infos(), VALVE_POSITION)],
    ids=["mode_2", "over_valve"],
)
async def test_no_write_after_a_command_without_direct_valve(hass: HomeAssistant, infos, underlying) -> None:
    sim = SpiritSim(hass).setup(mode="1" if underlying == VALVE_POSITION else "2")
    quirk, clock = make_quirk(hass, infos, underlying=underlying)
    await quirk.async_before_underlying_hvac_mode(underlying, "heat", "heat", None)
    await clock.elapse(60)
    assert sim.calls == []
    assert quirk._command_task is None


@pytest.mark.parametrize("cause", ["follow_device_changes", "underlying_tracking"])
async def test_command_with_a_cause_is_ignored(hass: HomeAssistant, cause: str) -> None:
    sim = SpiritSim(hass, comet=True).setup(mode="1", hvac="auto")
    quirk, clock = make_quirk(hass)
    for _ in range(SIGNATURE_MAX + 1):
        await quirk.async_before_underlying_hvac_mode(CLIMATE, "heat", "auto", cause)
        await clock.elapse(COMMAND_GAP)
    assert sim.calls == []
    assert quirk._signatures == []
    assert quirk._hvac_command_at is None
    # The same command with no cause is written again.
    await quirk.async_before_underlying_hvac_mode(CLIMATE, "auto", "auto", None)
    await clock.elapse(COMMAND_SETTLE_DELAY)
    assert sim.mode_writes == ["1"]


@pytest.mark.parametrize("comet", [False, True], ids=["spirit", "comet"])
async def test_off_starts_no_write(hass: HomeAssistant, comet: bool) -> None:
    sim = SpiritSim(hass, comet=comet).setup(mode="1")
    quirk, clock = make_quirk(hass)
    await quirk.async_start()
    vtherm = VThermSim(hass, quirk, sim)
    await vtherm.send("off")
    sim.device_sets("2")
    await clock.elapse(COMMAND_WINDOW + COMMAND_GAP)
    sim.device_sets("1")
    sim.device_sets("2")
    await clock.elapse(COMMAND_GAP)
    assert sim.calls == []
    assert (sim.hvac, sim.mode) == ("off", "2")
    assert quirk._corrections == []


async def test_off_cancels_a_pending_write(hass: HomeAssistant) -> None:
    sim = SpiritSim(hass, comet=True).setup(mode="1")
    quirk, clock = make_quirk(hass)
    vtherm = VThermSim(hass, quirk, sim)
    await vtherm.send("heat")
    await clock.elapse(2)
    await vtherm.send("off")
    await clock.elapse(60)
    assert sim.calls == []
    assert sim.hvac == "off"


async def test_reports_inside_and_after_the_window(hass: HomeAssistant) -> None:
    sim = SpiritSim(hass).setup(mode="1")
    quirk, clock = make_quirk(hass)
    await quirk.async_start()
    await quirk.async_before_underlying_hvac_mode(CLIMATE, "heat", "heat", None)
    await clock.elapse(2)
    sim.device_sets("2")  # inside the window: neither counted nor corrected at once
    await flush()
    assert sim.calls == []
    assert quirk._corrections == []
    await clock.elapse(COMMAND_SETTLE_DELAY)  # the task owns the correction
    assert sim.mode_writes == ["1"]
    assert quirk._corrections == []

    # After the window: counted, written, the 4th stops.
    await clock.elapse(COMMAND_WINDOW)
    for _ in range(MAX_CORRECTIONS):
        clock.pass_delay()
        sim.device_sets("2")
        await flush()
    assert sim.mode_writes == ["1"] * (MAX_CORRECTIONS + 1)
    assert len(quirk._corrections) == MAX_CORRECTIONS
    clock.pass_delay()
    sim.device_sets("2")
    await flush()
    assert sim.mode_writes == ["1"] * (MAX_CORRECTIONS + 1)
    assert stuck(quirk)


# ---------------------------------------------------------------------------
# Budget of the writes after commands
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("gap,stops", [(COMMAND_GAP, False), (COMMAND_GAP - 1, True)])
async def test_gap_between_writes(hass: HomeAssistant, gap: float, stops: bool) -> None:
    """The gap is compared strictly: exactly 60 s is allowed."""
    sim = SpiritSim(hass).setup(mode="1")
    quirk, clock = make_quirk(hass)
    await quirk.async_before_underlying_hvac_mode(CLIMATE, "heat", "heat", None)
    await clock.elapse(gap)
    await quirk.async_before_underlying_hvac_mode(CLIMATE, "heat", "heat", None)
    await clock.elapse(COMMAND_SETTLE_DELAY)
    assert sim.mode_writes == (["1"] if stops else ["1", "1"])
    assert stuck(quirk) is stops


async def test_at_most_ten_writes_an_hour(hass: HomeAssistant) -> None:
    sim = SpiritSim(hass).setup(mode="1")
    quirk, clock = make_quirk(hass)
    for _ in range(MAX_COMMAND_WRITES + 1):
        await quirk.async_before_underlying_hvac_mode(CLIMATE, "heat", "heat", None)
        await clock.elapse(300)
    assert sim.mode_writes == ["1"] * MAX_COMMAND_WRITES
    assert stuck(quirk)
    # Leaving OFF starts again.
    hass.states.async_set(VTHERM_ENTITY_ID, "off")
    await quirk.async_before_underlying_hvac_mode(CLIMATE, "heat", "off", None)
    assert not stuck(quirk)


async def test_vtherm_sending_heat_after_each_write(hass: HomeAssistant) -> None:
    """A VTherm that answers each write with heat: the quirk stops, it never sends a hvac_mode."""
    quirk, clock, sim, vtherm = await start_vtherm(hass)
    await vtherm.send("heat")
    for _ in range(5):
        await clock.elapse(COMMAND_SETTLE_DELAY)
        await vtherm.repair()
    await clock.elapse(COMMAND_GAP)
    assert stuck(quirk)
    assert sim.climate_calls == []
    assert len(sim.mode_writes) <= 3


# ---------------------------------------------------------------------------
# Loop signature
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("cycle", [60, 300, 600], ids=["1min", "5min", "10min_or_external_heat"])
async def test_repair_loop_stops_at_the_third_repeat(hass: HomeAssistant, cycle: int) -> None:
    """repair_incorrect_state (or a heat sent from outside) every cycle while the Comet shows auto."""
    quirk, clock, sim, vtherm = await start_vtherm(hass)
    await vtherm.send("heat")
    heats = 1
    for _ in range(10):
        await clock.elapse(cycle)
        if await vtherm.repair():
            heats += 1
        if stuck(quirk):
            break
    assert stuck(quirk)
    assert heats == SIGNATURE_MAX + 1  # the 4th heat
    # Leaving OFF (valve command), then one write after the 2nd and the 3rd heat.
    assert sim.mode_writes == ["1"] * SIGNATURE_MAX
    await clock.elapse(SIGNATURE_WINDOW)
    assert not await vtherm.repair()  # no endless loop: the Comet stays in heat
    assert (sim.hvac, sim.mode) == ("heat", "2")
    assert sim.climate_calls == []


async def test_alternation_heat_off_does_not_count(hass: HomeAssistant) -> None:
    """Window detection: heat, off, heat, off with the Comet in auto before each command."""
    quirk, clock, sim, vtherm = await start_vtherm(hass)
    for mode in ["heat", "off"] * 4:
        sim.set_hvac("auto")
        await vtherm.send(mode)
        await clock.elapse(600)
    assert quirk._signatures == []
    assert not stuck(quirk)
    assert sim.mode_writes == ["1"] * 4  # once after each heat


async def test_single_heat_after_off_does_not_count(hass: HomeAssistant) -> None:
    sim = SpiritSim(hass, comet=True).setup(mode="1", hvac="auto")
    quirk, clock = make_quirk(hass)
    await quirk.async_before_underlying_hvac_mode(CLIMATE, "off", "auto", None)
    await quirk.async_before_underlying_hvac_mode(CLIMATE, "heat", "auto", None)
    await clock.elapse(COMMAND_SETTLE_DELAY)
    assert quirk._signatures == []
    assert sim.mode_writes == ["1"]


async def test_signatures_expire(hass: HomeAssistant) -> None:
    sim = SpiritSim(hass, comet=True).setup(mode="1", hvac="auto")
    quirk, clock = make_quirk(hass)
    await quirk.async_before_underlying_hvac_mode(CLIMATE, "heat", "auto", None)
    for _ in range(SIGNATURE_MAX - 1):
        await clock.elapse(COMMAND_GAP)
        await quirk.async_before_underlying_hvac_mode(CLIMATE, "heat", "auto", None)
    await clock.elapse(SIGNATURE_WINDOW)
    await quirk.async_before_underlying_hvac_mode(CLIMATE, "heat", "auto", None)
    await clock.elapse(COMMAND_SETTLE_DELAY)
    assert len(quirk._signatures) == 1
    assert not stuck(quirk)
    assert len(sim.mode_writes) == SIGNATURE_MAX + 1


# ---------------------------------------------------------------------------
# Plugin Follow Device Changes
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("hypothesis", ["H1", "H2"])
async def test_plugin_adopts_auto(hass: HomeAssistant, hypothesis: str) -> None:
    """The plugin adopts auto: no write after its command, no signature, no stop."""
    quirk, clock, sim, vtherm = await start_vtherm(hass, hypothesis=hypothesis)
    await vtherm.send("heat")
    assert sim.hvac == "auto"
    assert await vtherm.plugin()  # adopts auto, with its cause
    for _ in range(6):
        await clock.elapse(600)
        assert not await vtherm.plugin()
    assert vtherm.mode == "auto"
    assert sim.mode_writes == ["1"]
    assert quirk._signatures == []
    assert not stuck(quirk)
    assert sim.climate_calls == []
    # H2: the mode went back to 2 inside the window; the next valve command corrects it.
    assert sim.mode == ("1" if hypothesis == "H1" else "2")
    await quirk.async_after_valve_command(command(80))
    await flush()
    assert sim.mode == "1"


async def test_plugin_with_vtherm_off(hass: HomeAssistant) -> None:
    """off stays off: the quirk writes nothing, so the Comet does not go to auto."""
    quirk, clock, sim, vtherm = await start_vtherm(hass)
    await vtherm.send("heat")
    await clock.elapse(COMMAND_SETTLE_DELAY)
    await vtherm.send("off")
    for _ in range(6):
        await clock.elapse(600)
        assert not await vtherm.plugin()
    assert (vtherm.mode, sim.hvac, sim.mode) == ("off", "off", "2")


# ---------------------------------------------------------------------------
# Configuration warning for the Comet on over_climate
# ---------------------------------------------------------------------------
def register_underlying(hass: HomeAssistant, model: str, model_id: str) -> None:
    device = make_device(hass, model=model, model_id=model_id)
    er.async_get(hass).async_get_or_create(
        "climate",
        "mqtt",
        "0x0015bc001b02_climate_zigbee2mqtt",
        config_entry=hass.config_entries.async_get_entry(device.config_entry_id),
        device_id=device.id,
        suggested_object_id="trv",
    )
    assert er.async_get(hass).async_get_entity_id("climate", "mqtt", "0x0015bc001b02_climate_zigbee2mqtt") == CLIMATE


COMET = ("Comet Zigbee wireless heater thermostat", "COZB0001")
SPIRIT = ("Spirit Zigbee wireless heater thermostat", "SPZB0001")


def plugin_switch(hass: HomeAssistant, state: str) -> str:
    config_entry = MockConfigEntry(domain="vtherm_follow_device_changes")
    config_entry.add_to_hass(hass)
    entity_id = er.async_get(hass).async_get_or_create(
        "switch",
        "vtherm_follow_device_changes",
        f"{VTHERM_ENTRY_ID}_follow_device_changes",
        config_entry=config_entry,
        suggested_object_id="salon_follow_device_changes",
    ).entity_id
    hass.states.async_set(entity_id, state)
    return entity_id


async def test_comet_loop_settings_repair(hass: HomeAssistant) -> None:
    register_underlying(hass, *COMET)
    SpiritSim(hass).setup()
    quirk, _ = make_quirk(hass, spirit_infos(repair_incorrect_state=True))
    issues = {issue.key: issue for issue in quirk.check_configuration()}
    assert issues["comet_loop_settings"].placeholders == {"settings": "repair_incorrect_state"}


async def test_comet_loop_settings_plugin_switch(hass: HomeAssistant) -> None:
    register_underlying(hass, *COMET)
    SpiritSim(hass).setup()
    switch = plugin_switch(hass, "on")
    quirk, _ = make_quirk(hass, spirit_infos(repair_incorrect_state=True))
    issues = {issue.key: issue for issue in quirk.check_configuration()}
    assert issues["comet_loop_settings"].placeholders == {
        "settings": f"repair_incorrect_state, {switch}"
    }
    hass.states.async_set(switch, "off")
    quirk, _ = make_quirk(hass)
    assert quirk.check_configuration() == []


async def test_comet_loop_settings_core_attribute(hass: HomeAssistant) -> None:
    """Older cores: the setting is in the vtherm_over_climate attribute."""
    register_underlying(hass, *COMET)
    SpiritSim(hass).setup()
    hass.states.async_set(
        VTHERM_ENTITY_ID, "heat", {"vtherm_over_climate": {"follow_underlying_temp_change": True}}
    )
    quirk, _ = make_quirk(hass)
    issues = {issue.key: issue for issue in quirk.check_configuration()}
    assert issues["comet_loop_settings"].placeholders == {"settings": "follow_underlying_temp_change"}


async def test_loop_settings_repair_for_the_spirit(hass: HomeAssistant) -> None:
    """The Spirit and the Comet work on the same principle: the same warning for both."""
    register_underlying(hass, *SPIRIT)
    SpiritSim(hass).setup()
    quirk, _ = make_quirk(hass, spirit_infos(repair_incorrect_state=True))
    issues = {issue.key: issue for issue in quirk.check_configuration()}
    assert issues["comet_loop_settings"].placeholders == {"settings": "repair_incorrect_state"}


@pytest.mark.parametrize(
    "device,infos,underlying",
    [
        (COMET, spirit_infos(), CLIMATE),  # both settings off
        (COMET, spirit_infos(repair_incorrect_state=True, **NO_VALVE), CLIMATE),
        (COMET, valve_infos(repair_incorrect_state=True), VALVE_POSITION),
    ],
    ids=["settings_off", "no_direct_valve", "over_valve"],
)
async def test_no_loop_warning(hass: HomeAssistant, device, infos, underlying) -> None:
    register_underlying(hass, *device)
    SpiritSim(hass).setup()
    plugin_switch(hass, "off")
    quirk, _ = make_quirk(hass, infos, underlying=underlying)
    assert "comet_loop_settings" not in [issue.key for issue in quirk.check_configuration()]


# ---------------------------------------------------------------------------
# Through the manager
# ---------------------------------------------------------------------------
async def test_hooks_through_the_manager(hass: HomeAssistant) -> None:
    """Real order of the hooks, real timers; the quirk of another underlying gets nothing."""
    from ..test_manager import make_manager  # noqa: PLC0415 - its autouse fixture stays there

    other_mode, other_position = "select.other_trv_mode", "number.other_valve_position"
    sim = SpiritSim(hass, comet=True).setup(mode="1")
    hass.states.async_set(other_mode, "1", {"options": ["1", "2"]})
    hass.states.async_set(other_position, "0", {"min": 0, "max": 255})
    eurotronic = {"quirk": "eurotronic_spzb0001", "options": {}}
    manager, _, _ = await make_manager(
        hass,
        {
            CLIMATE: {**eurotronic, "entities": ENTITIES},
            "climate.other": {
                **eurotronic,
                "entities": {"trv_mode": other_mode, "valve_position": other_position},
            },
        },
        underlying_entity_ids=[CLIMATE, "climate.other"],
        opening_degree_entity_ids=[VALVE_POSITION, other_position],
    )
    await manager.start_listening()
    await hass.async_block_till_done()
    quirk = manager.quirks[CLIMATE]

    # A command with a cause, then the device reports mode 2: an ordinary correction.
    await manager.async_before_underlying_hvac_mode(CLIMATE, "auto", "auto", "follow_device_changes")
    sim.device_sets("2")
    await hass.async_block_till_done()
    assert sim.mode_writes == ["1"]
    assert len(quirk._corrections) == 1

    # A command with no cause, then the report: not corrected at once, written after the delay.
    await manager.async_before_underlying_hvac_mode(CLIMATE, "heat", "auto", None)
    sim.receives("heat")
    await hass.async_block_till_done()
    assert sim.mode_writes == ["1"]
    await advance(hass, COMMAND_SETTLE_DELAY + 1)
    await hass.async_block_till_done()
    assert sim.mode_writes == ["1", "1"]
    assert len(quirk._corrections) == 1
    assert manager.quirks["climate.other"]._hvac_command_at is None
    assert hass.states.get(other_mode).state == "1"
    assert manager.stop_listening() is True
    await hass.async_block_till_done(wait_background_tasks=True)


async def test_leaving_off_order_through_the_manager(hass: HomeAssistant) -> None:
    """Hook before heat, heat, valve command: trv_mode reaches the device after heat."""
    from ..test_manager import make_manager  # noqa: PLC0415 - its autouse fixture stays there

    sim = SpiritSim(hass, comet=True).setup(mode="2", vtherm="off", hvac="off")
    manager, _, _ = await make_manager(
        hass,
        {CLIMATE: {"quirk": "eurotronic_spzb0001", "entities": ENTITIES, "options": {}}},
        opening_degree_entity_ids=[VALVE_POSITION],
    )
    await manager.start_listening()
    await hass.async_block_till_done()
    assert sim.calls == []  # VTherm off at startup

    await manager.async_before_underlying_hvac_mode(CLIMATE, "heat", "off", None)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert sim.events == []
    sim.receives("heat")
    await manager.async_after_valve_command(command(55))
    await hass.async_block_till_done(wait_background_tasks=True)
    assert sim.events == [("hvac", "heat"), ("mode", "1")]
    assert sim.calls == [("mode", "1"), ("position", 55)]
    assert (sim.mode, sim.hvac) == ("1", "auto")
    assert manager.stop_listening() is True
    await hass.async_block_till_done(wait_background_tasks=True)
