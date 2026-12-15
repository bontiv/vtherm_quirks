"""Tests of the descriptors of the quirk options."""

from __future__ import annotations

import re

import pytest
from homeassistant.core import HomeAssistant

from custom_components.vtherm_quirks.descriptors import LANGUAGE_PATTERN, async_describe
from custom_components.vtherm_quirks.quirks import QUIRKS, get_quirk


async def describe(hass: HomeAssistant, quirk_id: str, language: str | None = "en") -> dict:
    return (await async_describe(hass, [get_quirk(quirk_id)], language))[0]


def option(descriptor: dict, key: str) -> dict:
    return next(field for field in descriptor["options"] if field["key"] == key)


async def test_module_imports_without_a_serialization_library() -> None:
    """The module needs no voluptuous_serialize (absent from Home Assistant 2026.9 and later)."""
    import importlib
    import sys

    assert "voluptuous_serialize" not in sys.modules
    importlib.reload(importlib.import_module("custom_components.vtherm_quirks.descriptors"))
    assert "voluptuous_serialize" not in sys.modules


@pytest.mark.parametrize("quirk", QUIRKS, ids=lambda q: q.quirk_id)
async def test_every_registered_quirk_is_supported(hass: HomeAssistant, quirk) -> None:
    """A new quirk with a selector that the form cannot draw fails here."""
    descriptor = await describe(hass, quirk.quirk_id)
    assert [f["key"] for f in descriptor["options"]] == [str(m) for m in quirk.options_schema().schema]
    assert all(f["type"] in ("boolean", "number", "select") for f in descriptor["options"])
    assert [r["key"] for r in descriptor["entities"]] == [r.key for r in quirk.entity_roles()]
    assert descriptor["component"] is None
    # Every text of the English file is there: no label is a bare key.
    assert all(f["label"] != f["key"] for f in descriptor["options"])
    assert all(r["label"] != r["key"] for r in descriptor["entities"])


async def test_sonoff_trv_zbt_has_six_options_in_schema_order(hass: HomeAssistant) -> None:
    descriptor = await describe(hass, "sonoff_trv_zbt")
    assert [f["key"] for f in descriptor["options"]] == ["temperature_source", "delta", "pulse_delay", "hot_step", "pre_open", "slam_delay"]
    roles = {r["key"]: r for r in descriptor["entities"]}
    assert roles["heating_position"]["domains"] == ["number"] and roles["heating_position"]["required"] is True
    assert roles["sensor_select"]["domains"] == ["select", "switch"]
    assert roles["adaptive_control"]["required"] is False


async def test_quirk_without_option_has_an_empty_list(hass: HomeAssistant) -> None:
    assert (await describe(hass, "eurotronic_spzb0001"))["options"] == []


async def test_number_slider_select_and_boolean(hass: HomeAssistant) -> None:
    delta = option(await describe(hass, "sonoff_trv_zbt"), "delta")
    assert delta | {"label": None, "description": None} == {
        "key": "delta",
        "type": "number",
        "required": True,
        "default": 2.0,
        "min": 1.2,
        "max": 5.0,
        "step": 0.2,
        "unit": "\u00b0C",
        "mode": "slider",
        "label": None,
        "description": None,
    }
    source = option(await describe(hass, "sonoff_trv_zbt"), "temperature_source")
    assert source["type"] == "select"
    assert source["default"] == "local"
    assert source["choices"] == [
        {"value": "local", "label": "Local (built-in sensor)"},
        {"value": "remote", "label": "Remote (external temperature entity)"},
    ]
    assert option(await describe(hass, "moes_trv601"), "keep_schedule") | {"label": 0, "description": 0} == {
        "key": "keep_schedule",
        "type": "boolean",
        "required": True,
        "default": False,
        "label": 0,
        "description": 0,
    }


async def test_box_mode_is_kept(hass: HomeAssistant) -> None:
    field = option(await describe(hass, "honeywell_evohome"), "min_setpoint")
    assert (field["type"], field["mode"], field["min"], field["max"], field["step"]) == ("number", "box", 5.5, 30.0, 0.5)


async def test_french_and_german_labels(hass: HomeAssistant) -> None:
    fr = await describe(hass, "sonoff_trv_zbt", "fr")
    de = await describe(hass, "sonoff_trv_zbt", "de")
    en = await describe(hass, "sonoff_trv_zbt", "en")
    assert option(fr, "delta")["label"] != option(en, "delta")["label"]
    assert option(de, "delta")["label"] != option(en, "delta")["label"]
    assert fr["entities"][0]["label"] != en["entities"][0]["label"]


async def test_missing_key_falls_back_to_english(hass: HomeAssistant) -> None:
    from unittest.mock import patch

    real = __import__("custom_components.vtherm_quirks.descriptors", fromlist=["x"]).async_get_translations

    async def fake(hass_, language, category, integrations):
        data = await real(hass_, language, category, integrations)
        if language == "de":
            data = {k: v for k, v in data.items() if not k.endswith("data.delta")}
        return data

    with patch("custom_components.vtherm_quirks.descriptors.async_get_translations", new=fake):
        de = await describe(hass, "sonoff_trv_zbt", "de")
        en = await describe(hass, "sonoff_trv_zbt", "en")
    assert option(de, "delta")["label"] == option(en, "delta")["label"]
    assert option(de, "pulse_delay")["label"] != option(en, "pulse_delay")["label"]


async def test_unknown_language_gives_english(hass: HomeAssistant) -> None:
    assert await describe(hass, "sonoff_trv_zbt", "xx") == await describe(hass, "sonoff_trv_zbt", "en")


async def test_language_pattern() -> None:
    for good in ("en", "fr", "pt-BR", "zh-Hans-CN", "fil"):
        assert re.match(LANGUAGE_PATTERN, good), good
    for bad in ("../en", "fr;x", "e", "english", "", "en_US", "FR"):
        assert not re.match(LANGUAGE_PATTERN, bad), bad


async def test_no_description_has_an_unfilled_placeholder(hass: HomeAssistant) -> None:
    for language in ("en", "fr", "de"):
        for descriptor in await async_describe(hass, QUIRKS, language):
            for field in [*descriptor["options"], *descriptor["entities"]]:
                assert not re.search(r"\{\w*\}", field["description"]), (language, field["key"])


@pytest.mark.parametrize("quirk", QUIRKS, ids=lambda q: q.quirk_id)
async def test_defaults_are_accepted_by_resolve_options(hass: HomeAssistant, quirk) -> None:
    """A form drawn from the descriptor and the config flow accept the same values."""
    descriptor = await describe(hass, quirk.quirk_id)
    defaults = {f["key"]: f["default"] for f in descriptor["options"]}
    assert quirk.resolve_options(defaults) == quirk.resolve_options({})
    for field in descriptor["options"]:
        if field["type"] == "number":
            assert field["min"] <= field["default"] <= field["max"]
