"""Where the setpoint VTherm last sent is read: underlying_diagnostics, then the legacy attribute."""

from __future__ import annotations

import logging
from types import SimpleNamespace
from typing import Any

import pytest
from homeassistant.core import HomeAssistant

from custom_components.vtherm_quirks.quirks.base import BaseQuirk, _find_last_sent_temperature

from ..common import VTHERM_ENTITY_ID

CLIMATE = "climate.trv"


def entry(entity_id: str = CLIMATE, value: Any = 19.5) -> SimpleNamespace:
    return SimpleNamespace(entity_id=entity_id, last_sent_temperature=value)


def runtime_with(*states: SimpleNamespace) -> SimpleNamespace:
    return SimpleNamespace(entity_id=VTHERM_ENTITY_ID, underlying_diagnostics=states)


def legacy_attributes(underlyings: Any) -> dict[str, Any]:
    return {"vtherm_over_climate": {"underlying_temperature_tracking": {"underlyings": underlyings}}}


def test_entry_of_the_entity(hass: HomeAssistant) -> None:
    runtime = runtime_with(entry("climate.other", 21.0), entry())
    assert _find_last_sent_temperature(hass, runtime, CLIMATE) == (True, 19.5)


def test_diagnostics_win_over_the_legacy_attribute(hass: HomeAssistant) -> None:
    hass.states.async_set(VTHERM_ENTITY_ID, "heat", legacy_attributes({CLIMATE: {"last_sent_temperature": 21.0}}))
    assert _find_last_sent_temperature(hass, runtime_with(entry()), CLIMATE) == (True, 19.5)


@pytest.mark.parametrize("value", [None, "unknown"])
def test_bad_value_in_diagnostics_is_unknown_and_not_replaced(hass: HomeAssistant, value: Any) -> None:
    hass.states.async_set(VTHERM_ENTITY_ID, "heat", legacy_attributes({CLIMATE: {"last_sent_temperature": 21.0}}))
    assert _find_last_sent_temperature(hass, runtime_with(entry(value=value)), CLIMATE) == (True, None)


@pytest.mark.parametrize(
    "runtime",
    [
        SimpleNamespace(entity_id=VTHERM_ENTITY_ID),  # a core older than vtherm_api 0.14.1
        SimpleNamespace(entity_id=VTHERM_ENTITY_ID, underlying_diagnostics=None),
        runtime_with(),
        runtime_with(entry("climate.other", 21.0)),
    ],
)
def test_legacy_attribute_without_diagnostics(hass: HomeAssistant, runtime: SimpleNamespace) -> None:
    hass.states.async_set(VTHERM_ENTITY_ID, "heat", legacy_attributes({CLIMATE: {"last_sent_temperature": "20.5"}}))
    assert _find_last_sent_temperature(hass, runtime, CLIMATE) == (True, 20.5)


@pytest.mark.parametrize("value", [None, "unknown"])
def test_bad_legacy_value_is_unknown(hass: HomeAssistant, value: Any) -> None:
    hass.states.async_set(VTHERM_ENTITY_ID, "heat", legacy_attributes({CLIMATE: {"last_sent_temperature": value}}))
    assert _find_last_sent_temperature(hass, SimpleNamespace(entity_id=VTHERM_ENTITY_ID), CLIMATE) == (True, None)


@pytest.mark.parametrize(
    "attributes",
    [
        {},
        {"vtherm_over_climate": "bad"},
        {"vtherm_over_climate": {"underlying_temperature_tracking": "bad"}},
        legacy_attributes("bad"),
        legacy_attributes({"climate.other": {"last_sent_temperature": 21.0}}),
        legacy_attributes({CLIMATE: "bad"}),
    ],
)
def test_no_source(hass: HomeAssistant, attributes: dict[str, Any]) -> None:
    hass.states.async_set(VTHERM_ENTITY_ID, "heat", attributes)
    assert _find_last_sent_temperature(hass, SimpleNamespace(entity_id=VTHERM_ENTITY_ID), CLIMATE) == (False, None)


def test_no_source_without_the_vtherm_state(hass: HomeAssistant) -> None:
    assert _find_last_sent_temperature(hass, SimpleNamespace(entity_id=VTHERM_ENTITY_ID), CLIMATE) == (False, None)
    assert _find_last_sent_temperature(hass, SimpleNamespace(), CLIMATE) == (False, None)


def test_warning_once_per_quirk(hass: HomeAssistant, caplog: pytest.LogCaptureFixture) -> None:
    runtime = SimpleNamespace(entity_id=VTHERM_ENTITY_ID)
    quirk = BaseQuirk(hass, runtime, CLIMATE, {}, {})  # type: ignore[arg-type]
    with caplog.at_level(logging.WARNING):
        assert quirk.last_sent_temperature() is None
        assert quirk.last_sent_temperature() is None
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING and CLIMATE in r.getMessage()]
    assert len(warnings) == 1


def test_no_warning_when_a_source_has_the_entity(hass: HomeAssistant, caplog: pytest.LogCaptureFixture) -> None:
    quirk = BaseQuirk(hass, runtime_with(entry(value=None)), CLIMATE, {}, {})  # type: ignore[arg-type]
    with caplog.at_level(logging.WARNING):
        assert quirk.last_sent_temperature() is None
    assert not caplog.records
