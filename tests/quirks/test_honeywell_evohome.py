"""Tests of the Honeywell Evohome quirk."""
from __future__ import annotations

import pytest
import voluptuous as vol
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from pytest_homeassistant.common import MockConfigEntry

from custom_components.vtherm_quirks.quirks import (
    QUIRKS,
    compatible_quirks,
    detect_quirk,
    get_quirk,
)
from custom_components.vtherm_quirks.quirks.honeywell_evohome import (
    HoneywellEvohomeQuirk,
)

from ..common import CLIMATE, FakeRuntime, vtherm_entry_infos


def make_quirk(
    hass: HomeAssistant, mode: str | None = "heat", **options: float
) -> HoneywellEvohomeQuirk:
    runtime = FakeRuntime(hass)
    runtime.vtherm_hvac_mode = mode
    return HoneywellEvohomeQuirk(
        hass, runtime, CLIMATE, {}, HoneywellEvohomeQuirk.resolve_options(options)
    )


def add_device(hass: HomeAssistant, domain: str) -> dr.DeviceEntry:
    config_entry = MockConfigEntry(domain=domain)
    config_entry.add_to_hass(hass)
    return dr.async_get(hass).async_get_or_create(
        config_entry_id=config_entry.entry_id,
        identifiers={(domain, "04:123456")},
    )


def test_registered_for_over_climate_only() -> None:
    """The quirk is discovered, has no entity role and is offered to over_climate only."""
    assert get_quirk("honeywell_evohome") is HoneywellEvohomeQuirk
    assert HoneywellEvohomeQuirk in QUIRKS
    assert HoneywellEvohomeQuirk.entity_roles() == []
    infos = vtherm_entry_infos(auto_regulation_mode="auto_regulation_slow")
    assert HoneywellEvohomeQuirk in compatible_quirks(infos)
    assert HoneywellEvohomeQuirk not in compatible_quirks(
        {"thermostat_type": "thermostat_over_switch"}
    )
    assert HoneywellEvohomeQuirk not in compatible_quirks(
        {"thermostat_type": "thermostat_over_valve"}
    )


def test_default_minimum_is_6(hass: HomeAssistant) -> None:
    """Without any option the minimum is 6 °C."""
    assert HoneywellEvohomeQuirk.resolve_options({}) == {"min_setpoint": 6.0}


@pytest.mark.parametrize("value", [5.0, 5.4, 31.0])
def test_invalid_minimum_is_refused(value: float) -> None:
    """Below 5.5 °C or above the upper bound, the option is refused."""
    with pytest.raises(vol.Invalid):
        HoneywellEvohomeQuirk.resolve_options({"min_setpoint": value})


def test_minimum_5_5_is_accepted() -> None:
    assert HoneywellEvohomeQuirk.resolve_options({"min_setpoint": 5.5}) == {
        "min_setpoint": 5.5
    }


@pytest.mark.parametrize("step", [0.1, 0.5, 1.0])
def test_floor_replaces_a_lower_value(hass: HomeAssistant, step: float) -> None:
    """5 °C becomes 6 °C whatever the regulation step."""
    assert make_quirk(hass).adjust_regulated_temperature(5.0, step, None) == 6.0


@pytest.mark.parametrize("step", [0.1, 0.5, 1.0])
def test_higher_value_is_untouched(hass: HomeAssistant, step: float) -> None:
    """21 °C is returned unchanged (None keeps the desired value)."""
    assert make_quirk(hass).adjust_regulated_temperature(21.0, step, None) is None


def test_value_equal_to_the_minimum_is_untouched(hass: HomeAssistant) -> None:
    assert make_quirk(hass).adjust_regulated_temperature(6.0, 0.5, None) is None


@pytest.mark.parametrize(
    ("minimum", "step", "expected"),
    [
        (5.5, 0.1, 5.5),
        (5.5, 0.5, 5.5),
        # 5.5 would be rounded to 5 by the core with a step of 1: it is raised.
        (5.5, 1.0, 6.0),
        (6.0, 1.0, 6.0),
        (6.5, 1.0, 7.0),
    ],
)
def test_floor_is_compatible_with_the_regulation_step(
    hass: HomeAssistant, minimum: float, step: float, expected: float
) -> None:
    """The floor survives the rounding the core applies afterwards."""
    quirk = make_quirk(hass, min_setpoint=minimum)
    assert quirk.adjust_regulated_temperature(5.0, step, None) == expected


def test_floor_is_capped_by_the_zone_maximum(hass: HomeAssistant) -> None:
    """A minimum above what the zone accepts is lowered to its maximum."""
    hass.states.async_set(CLIMATE, "heat", {"max_temp": 5.8})
    assert make_quirk(hass).adjust_regulated_temperature(5.0, 0.5, None) == 5.8


def test_nothing_when_vtherm_is_off(hass: HomeAssistant) -> None:
    """When VTherm is off the value is left alone, even below the minimum."""
    quirk = make_quirk(hass, mode="off")
    assert quirk.adjust_regulated_temperature(5.0, 0.5, None) is None


def test_hvac_mode_hooks_are_not_defined() -> None:
    """The quirk never changes the HVAC mode of the zone."""
    assert not hasattr(HoneywellEvohomeQuirk, "async_before_underlying_hvac_mode")


async def test_match_ramses_cc_device(hass: HomeAssistant) -> None:
    """A RAMSES CC device is detected, a device of another integration is not."""
    infos = vtherm_entry_infos(auto_regulation_mode="auto_regulation_slow")
    assert detect_quirk(add_device(hass, "ramses_cc"), infos) is HoneywellEvohomeQuirk
    assert detect_quirk(add_device(hass, "mqtt"), infos) is None
    assert not HoneywellEvohomeQuirk.match_device(add_device(hass, "zha"))
