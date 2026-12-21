"""The helper that reads the setpoint VTherm last sent in underlying_diagnostics."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from custom_components.vtherm_quirks.quirks.base import last_sent_temperature

CLIMATE = "climate.trv"


def runtime_with(*states: SimpleNamespace) -> SimpleNamespace:
    return SimpleNamespace(underlying_diagnostics=states)


def test_entry_of_the_entity() -> None:
    other = SimpleNamespace(entity_id="climate.other", last_sent_temperature=21.0)
    mine = SimpleNamespace(entity_id=CLIMATE, last_sent_temperature=19.5)
    assert last_sent_temperature(runtime_with(other, mine), CLIMATE) == 19.5


@pytest.mark.parametrize(
    "runtime",
    [
        SimpleNamespace(),  # a core older than vtherm_api 0.14.1
        SimpleNamespace(underlying_diagnostics=None),
        runtime_with(),
        runtime_with(SimpleNamespace(entity_id="climate.other", last_sent_temperature=21.0)),
        runtime_with(SimpleNamespace(entity_id=CLIMATE, last_sent_temperature=None)),
        runtime_with(SimpleNamespace(entity_id=CLIMATE, last_sent_temperature="unknown")),
    ],
)
def test_unknown_setpoint(runtime: SimpleNamespace) -> None:
    assert last_sent_temperature(runtime, CLIMATE) is None
