"""Tests of the Aqara W600 quirk.

The closed loop tests simulate the reading of the device (steps of 0.5 °C, fresh or
late reports) and the offset formula of the core.
"""

from __future__ import annotations

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.util.unit_system import US_CUSTOMARY_SYSTEM
from vtherm_api import CalibrationOffsetRequest

from custom_components.vtherm_quirks.quirks import aqara_w600, detect_quirk
from custom_components.vtherm_quirks.quirks.aqara_w600 import STALE_TIMEOUT, AqaraW600Quirk

from ..common import CLIMATE, W600_OFFSET, FakeRuntime, add_w600_device, device_of, vtherm_entry_infos
from ..test_manager import make_manager

ENTITIES = {"temperature_offset": W600_OFFSET}
LIMIT = 12.7
CALIBRATION = {
    "auto_regulation_mode": "auto_regulation_none",
    "sync_device_internal_temp": True,
    "sync_with_calibration": True,
}


class Clock:
    """Replaces the monotonic clock of the quirk."""

    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    fake = Clock()
    monkeypatch.setattr(aqara_w600, "monotonic", fake)
    return fake


def make_quirk(hass: HomeAssistant, **infos) -> AqaraW600Quirk:
    runtime = FakeRuntime(hass, vtherm_entry_infos(**{**CALIBRATION, **infos}))
    return AqaraW600Quirk(hass, runtime, CLIMATE, ENTITIES, AqaraW600Quirk.resolve_options({}))


def core_offset(reading: float, room: float, current: float) -> float:
    """The offset VTherm computes: rounded to 0.1, then clamped."""
    return min(LIMIT, max(-LIMIT, round((room - (reading - current)) * 10) / 10))


def request(reading: float, room: float, current: float = 0.0, climate: str = CLIMATE) -> CalibrationOffsetRequest:
    offset = core_offset(reading, room, current)
    return CalibrationOffsetRequest(
        climate_entity_id=climate,
        calibration_entity_id=W600_OFFSET,
        offset=offset,
        requested_offset=offset,
        current_offset=current,
        local_temperature=reading,
        room_temperature=room,
        min_offset=-LIMIT,
        max_offset=LIMIT,
        step=0.1,
    )


# ---------------------------------------------------------------------------
# Detection
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "device",
    [{}, {"manufacturer": " AQARA ", "model": "radiator thermostat w600 "}],
    ids=["as registered", "case and spaces"],
)
def test_detects_the_w600(hass: HomeAssistant, device: dict) -> None:
    entry = device_of(hass, add_w600_device(hass, **device))
    assert detect_quirk(entry, vtherm_entry_infos(**CALIBRATION)) is AqaraW600Quirk


@pytest.mark.parametrize(
    "device",
    [
        {"model": "Climate Sensor W100"},
        {"model": None},
        {"manufacturer": "Other"},
        {"manufacturer": None},
        {"platform": "mqtt"},
        {"platform": "zha"},
    ],
    ids=str,
)
def test_rejects_other_devices(hass: HomeAssistant, device: dict) -> None:
    """The model id is the one of the W600 in every case: it is not enough."""
    assert not AqaraW600Quirk.match_device(device_of(hass, add_w600_device(hass, **device)))


@pytest.mark.parametrize("disabled", [False, True])
def test_discovers_the_offset(hass: HomeAssistant, disabled: bool) -> None:
    found = add_w600_device(hass, offset_disabled=disabled)
    assert found["temperature_offset"] == W600_OFFSET
    assert AqaraW600Quirk.discover_entities(hass, device_of(hass, found)) == ENTITIES


def test_discovers_nothing_without_offset(hass: HomeAssistant) -> None:
    device = device_of(hass, add_w600_device(hass, offset=False))
    assert AqaraW600Quirk.discover_entities(hass, device) == {"temperature_offset": None}


# ---------------------------------------------------------------------------
# Hook
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("room", [20.5, 20.4, 20.6, 20.25, 20.75])
def test_keeps_the_offset_within_half_a_step(hass: HomeAssistant, clock: Clock, room: float) -> None:
    assert make_quirk(hass).adjust_calibration_offset(request(20.5, room, 1.3)) == 1.3


@pytest.mark.parametrize("room", [20.2, 20.8, 18.0])
def test_keeps_the_value_of_the_core_further_away(hass: HomeAssistant, clock: Clock, room: float) -> None:
    assert make_quirk(hass).adjust_calibration_offset(request(20.5, room, 1.3)) is None


def test_waits_for_the_reading_after_a_correction(hass: HomeAssistant, clock: Clock) -> None:
    quirk = make_quirk(hass)
    assert quirk.adjust_calibration_offset(request(22.0, 20.0)) is None  # writes -2.0
    clock.now += 60
    assert quirk.adjust_calibration_offset(request(22.0, 20.0, -2.0)) == -2.0
    # The reading moved: it is judged again.
    assert quirk.adjust_calibration_offset(request(20.5, 20.0, -2.0)) is None
    assert quirk.adjust_calibration_offset(request(20.0, 20.0, -2.5)) == -2.5


def test_corrects_again_after_the_timeout(hass: HomeAssistant, clock: Clock) -> None:
    quirk = make_quirk(hass)
    assert quirk.adjust_calibration_offset(request(22.0, 20.0)) is None
    clock.now += STALE_TIMEOUT - 1
    assert quirk.adjust_calibration_offset(request(22.0, 20.0)) == 0.0
    clock.now += 1
    assert quirk.adjust_calibration_offset(request(22.0, 20.0)) is None


def test_a_fresh_reading_may_not_move(hass: HomeAssistant, clock: Clock) -> None:
    """20.7 reads 20.5; after -0.3, 20.4 still reads 20.5: 0.2 °C is left until the timeout."""
    quirk = make_quirk(hass)
    assert core_offset(20.5, 20.2, 0.0) == -0.3
    assert quirk.adjust_calibration_offset(request(20.5, 20.2)) is None
    clock.now += STALE_TIMEOUT - 1
    assert quirk.adjust_calibration_offset(request(20.5, 20.2, -0.3)) == -0.3
    clock.now += 1
    assert quirk.adjust_calibration_offset(request(20.5, 20.2, -0.3)) is None  # 20.1 reads 20.0
    clock.now += 5
    assert quirk.adjust_calibration_offset(request(20.0, 20.2, -0.6)) == -0.6


def test_an_offset_at_its_limit_is_not_waited_for(hass: HomeAssistant, clock: Clock) -> None:
    quirk = make_quirk(hass)
    assert quirk.adjust_calibration_offset(request(10.0, 20.0, LIMIT)) is None
    # Same reading: a correction that is possible again is not held.
    assert quirk.adjust_calibration_offset(request(10.0, 9.0, LIMIT)) is None


def test_fahrenheit_tolerance(hass: HomeAssistant, clock: Clock) -> None:
    """Home Assistant shows whole °F: the reading is off by 0.5 °F at best."""
    hass.config.units = US_CUSTOMARY_SYSTEM
    quirk = make_quirk(hass)
    assert quirk.adjust_calibration_offset(request(69, 69.5, 1.0)) == 1.0
    assert quirk.adjust_calibration_offset(request(69, 69.6, 1.0)) is None


# ---------------------------------------------------------------------------
# Closed loop
# ---------------------------------------------------------------------------
NEEDED = 1.9  # the device is 1.9 °C colder than the room


def simulate(
    quirk: AqaraW600Quirk | None, clock: Clock, room: float, noise: list[float], report_every: int = 1
) -> list[float]:
    """Offset after each minute, 4 hours. The device reports every ``report_every`` minutes."""
    offset, reading, offsets = 0.0, 0.0, []
    for minute in range(240):
        if minute % report_every == 0:
            reading = round((room - NEEDED + offset) * 2) / 2
        sensor = round(room + noise[minute % len(noise)], 1)
        adjusted = quirk.adjust_calibration_offset(request(reading, sensor, offset)) if quirk else None
        offset = core_offset(reading, sensor, offset) if adjusted is None else adjusted
        offsets.append(offset)
        clock.now += 60
    return offsets


def changes(offsets: list[float]) -> int:
    """Changes of the offset once it had an hour to settle."""
    settled = offsets[60:]
    return sum(before != after for before, after in zip(settled, settled[1:], strict=False))


ROOMS = [20.0, 20.1, 20.2, 20.3, 20.4]  # every position in a step of the reading


def test_closed_loop_steady_room(hass: HomeAssistant, clock: Clock) -> None:
    """The offset settles near the value needed, wherever the room is in a step. The core alone does not."""
    assert sum(changes(simulate(None, clock, room, [0.0])) for room in ROOMS) > 500
    for room in ROOMS:
        offsets = simulate(make_quirk(hass), clock, room, [0.0])
        assert changes(offsets) == 0
        assert offsets[-1] == pytest.approx(NEEDED, abs=0.5)


def test_closed_loop_sensor_noise(hass: HomeAssistant, clock: Clock) -> None:
    """A sensor moving by 0.1 °C: no change in most positions, fewer than the core in the others.

    Near the limit of the tolerance the noise still moves the offset: a known limit.
    """
    noise = [0.0, 0.1, 0.0, -0.1]
    core = [changes(simulate(None, clock, room, noise)) for room in ROOMS]
    quirk = [changes(simulate(make_quirk(hass), clock, room, noise)) for room in ROOMS]
    assert quirk.count(0) >= 3
    assert all(with_quirk < alone for with_quirk, alone in zip(quirk, core, strict=True))
    assert sum(quirk) < sum(core) / 3


def test_closed_loop_stale_reading(hass: HomeAssistant, clock: Clock) -> None:
    """Reports every 15 minutes: the formula of the core runs away, the quirk does not."""
    assert max(simulate(None, clock, 20.3, [0.0], 15)) == LIMIT
    quirk = simulate(make_quirk(hass), clock, 20.3, [0.0], 15)
    assert max(quirk) <= NEEDED + 0.5
    assert quirk[-1] == pytest.approx(NEEDED, abs=0.35)


# ---------------------------------------------------------------------------
# Manager
# ---------------------------------------------------------------------------
async def test_through_the_manager(hass: HomeAssistant) -> None:
    """The offset reaches the quirk of its climate, and each one keeps its own state."""
    other = "climate.other"
    conf = {"quirk": "aqara_w600", "entities": ENTITIES, "options": {}}
    manager, _, _ = await make_manager(
        hass, {CLIMATE: conf, other: conf}, underlying_entity_ids=[CLIMATE, other], **CALIBRATION
    )
    assert manager.adjust_calibration_offset(request(22.0, 20.0)) is None
    assert manager.adjust_calibration_offset(request(22.0, 20.0, -2.0)) == -2.0
    assert manager.adjust_calibration_offset(request(22.0, 20.0, -2.0, climate=other)) is None


# ---------------------------------------------------------------------------
# Repairs
# ---------------------------------------------------------------------------
def issue_keys(quirk: AqaraW600Quirk) -> list[str]:
    return [issue.key for issue in quirk.check_configuration()]


@pytest.mark.parametrize("key", ["sync_device_internal_temp", "sync_with_calibration"])
def test_reports_the_calibration_off(hass: HomeAssistant, key: str) -> None:
    add_w600_device(hass)
    quirk = make_quirk(hass, **{key: False})
    assert issue_keys(quirk) == ["w600_calibration_sync_off"]
    quirk.runtime.entry_infos[key] = True
    assert issue_keys(quirk) == []


def test_reports_an_old_firmware(hass: HomeAssistant) -> None:
    device = device_of(hass, add_w600_device(hass, sw_version="1.0.1.1"))
    quirk = make_quirk(hass)
    (issue,) = quirk.check_configuration()
    assert issue.key == "w600_old_firmware"
    assert issue.placeholders == {"version": "1.0.1.1", "tested": "1.1.1.2"}
    dr.async_get(hass).async_update_device(device.id, sw_version="1.1.1.2")
    assert issue_keys(quirk) == []


@pytest.mark.parametrize("version", ["1.1.1.10", "1.2", "unknown", "1.0.1-beta", "", None])
def test_newer_or_unreadable_firmware_reports_nothing(hass: HomeAssistant, version: str | None) -> None:
    add_w600_device(hass, sw_version=version)
    assert issue_keys(make_quirk(hass)) == []


def test_no_device_reports_nothing(hass: HomeAssistant) -> None:
    assert issue_keys(make_quirk(hass)) == []
