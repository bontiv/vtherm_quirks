"""Tests of the declaration of the UI plugin to vtherm_dashboard."""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from pytest_homeassistant.common import MockConfigEntry
from vtherm_api import VThermAPI

import custom_components.vtherm_quirks as plugin
from custom_components.vtherm_quirks import const

from .common import add_service_entry, add_vtherm_entry

MANIFEST = Path(plugin.__file__).parent / "manifest.json"


@pytest.fixture
def www(tmp_path: Path):
    """A folder with the built module, in place of www/."""
    (tmp_path / "vtherm-quirks.js").write_text("export {};", encoding="utf-8")
    with patch.object(plugin, "WWW_DIR", tmp_path):
        yield tmp_path


@pytest.fixture
def http(hass: HomeAssistant):
    hass.http = MagicMock()
    hass.http.async_register_static_paths = AsyncMock()
    return hass.http


def declared(hass: HomeAssistant):
    return {p.id: p for p in VThermAPI.get_vtherm_api(hass).get_ui_plugins()}


def with_dashboard(hass: HomeAssistant) -> None:
    hass.config.components.add("vtherm_dashboard")


def test_constants_and_manifest() -> None:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assert const.MANIFEST_VERSION == manifest["version"]
    assert const.UI_PLUGIN_ID == "vtherm_quirks"
    assert const.STATIC_URL == "/vtherm_quirks_static"
    assert const.UI_MODULE_NAME == "vtherm-quirks.js"
    assert const.DASHBOARD_VERSION == ">=0.4,<1.0"
    assert const.WWW_DIR == MANIFEST.parent / "www"
    assert "vtherm_dashboard" not in manifest["dependencies"]
    assert {"versatile_thermostat", "http", "vtherm_dashboard"} <= set(manifest["after_dependencies"])


def test_dashboard_version_follows_the_grammar_of_the_dashboard() -> None:
    """Each comparator gives at least a major and a minor number: the dashboard refuses `<1` and drops the plugin."""
    comparator = re.compile(r"^(>=|<=|==|>|<)\s*(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(\.(0|[1-9][0-9]*))?(-[0-9A-Za-z.-]+)?$")
    for part in const.DASHBOARD_VERSION.split(","):
        assert comparator.match(part.strip()), part


async def test_registered_with_only_the_service_entry(hass: HomeAssistant, www, http) -> None:
    with_dashboard(hass)
    await add_service_entry(hass, setup=True)
    found = declared(hass)["vtherm_quirks"]
    assert found.js_url == f"/vtherm_quirks_static/vtherm-quirks.js?v={const.MANIFEST_VERSION}"
    assert found.dashboard_version == ">=0.4,<1.0"
    assert list(found.requires) == ["core"]
    assert list(found.load_after) == ["core_tpi"]
    http.async_register_static_paths.assert_awaited_once()
    config = http.async_register_static_paths.await_args.args[0][0]
    assert (config.url_path, config.path, config.cache_headers) == ("/vtherm_quirks_static", str(www), False)


async def test_the_url_carries_the_version(hass: HomeAssistant, www, http) -> None:
    with_dashboard(hass)
    with patch.object(plugin, "MANIFEST_VERSION", "9.9.9"):
        await add_service_entry(hass, setup=True)
    assert declared(hass)["vtherm_quirks"].js_url.endswith("?v=9.9.9")


async def test_set_up_twice_registers_once(hass: HomeAssistant, www, http) -> None:
    with_dashboard(hass)
    service = await add_service_entry(hass, setup=True)
    assert await hass.config_entries.async_reload(service.entry_id)
    await hass.async_block_till_done()
    assert list(declared(hass)) == ["vtherm_quirks"]
    http.async_register_static_paths.assert_awaited_once()


async def test_unload_withdraws_and_setup_registers_again(hass: HomeAssistant, www, http) -> None:
    with_dashboard(hass)
    service = await add_service_entry(hass, setup=True)
    assert await hass.config_entries.async_unload(service.entry_id)
    assert declared(hass) == {}
    assert await hass.config_entries.async_setup(service.entry_id)
    assert list(declared(hass)) == ["vtherm_quirks"]
    await hass.config_entries.async_remove(service.entry_id)
    assert declared(hass) == {}


async def test_quirk_entries_leave_the_declaration_alone(hass: HomeAssistant, www, http) -> None:
    with_dashboard(hass)
    add_vtherm_entry(hass, "vt1", name="One")
    await add_service_entry(hass, setup=True)
    entry = MockConfigEntry(domain=const.DOMAIN, unique_id="vt1", data={"target_vtherm_unique_id": "vt1", "quirks": {}})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    assert list(declared(hass)) == ["vtherm_quirks"]
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert list(declared(hass)) == ["vtherm_quirks"]
    await hass.config_entries.async_remove(entry.entry_id)
    assert list(declared(hass)) == ["vtherm_quirks"]


@pytest.mark.parametrize("dashboard", [True, False], ids=["module absent", "both absent"])
async def test_nothing_without_the_module_or_the_dashboard(hass: HomeAssistant, http, tmp_path: Path, caplog, dashboard: bool) -> None:
    """No built module, or no dashboard, or both: nothing is registered and nothing is logged above debug."""
    if dashboard:
        with_dashboard(hass)
    with patch.object(plugin, "WWW_DIR", tmp_path), caplog.at_level(logging.DEBUG):
        service = await add_service_entry(hass, setup=True)
    assert service.state is ConfigEntryState.LOADED
    assert declared(hass) == {}
    http.async_register_static_paths.assert_not_awaited()
    assert not [r for r in caplog.records if r.name.startswith("custom_components.vtherm_quirks") and r.levelno >= logging.WARNING]


async def test_nothing_without_the_dashboard_with_a_module(hass: HomeAssistant, www, http, caplog) -> None:
    with caplog.at_level(logging.DEBUG):
        await add_service_entry(hass, setup=True)
    assert declared(hass) == {}
    http.async_register_static_paths.assert_not_awaited()
    assert not [r for r in caplog.records if r.name.startswith("custom_components.vtherm_quirks") and r.levelno >= logging.WARNING]


async def test_quirks_still_work_without_the_module(hass: HomeAssistant, tmp_path: Path) -> None:
    """A quirk entry sets up and its factory registers although nothing of the UI exists."""
    add_vtherm_entry(hass, "vt1", name="One")
    await add_service_entry(hass)
    entry = MockConfigEntry(domain=const.DOMAIN, unique_id="vt1", data={"target_vtherm_unique_id": "vt1", "quirks": {}})
    entry.add_to_hass(hass)
    with patch.object(plugin, "WWW_DIR", tmp_path):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    assert VThermAPI.get_vtherm_api(hass).get_feature_manager("vtherm_quirks") is not None
