"""Tests of the service entry "Dashboard integration" and its repair."""

from __future__ import annotations

from unittest.mock import patch

import pytest
from homeassistant import config_entries
from homeassistant.config_entries import ConfigEntryDisabler, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import issue_registry as ir
from homeassistant.setup import async_setup_component
from pytest_homeassistant.common import MockConfigEntry

from custom_components.vtherm_quirks.const import DOMAIN
from custom_components.vtherm_quirks.quirk_config import quirk_entries, service_entry, service_usable
from custom_components.vtherm_quirks.repairs import async_sync_service_issue

from .common import add_service_entry, add_vtherm_entry

ISSUE = "dashboard_service_missing"


def quirk_entry(vtherm_id: str = "vt1", quirks: dict | None = None) -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        title=vtherm_id,
        unique_id=vtherm_id,
        data={"target_vtherm_unique_id": vtherm_id, "quirks": quirks or {}},
    )


def issue(hass: HomeAssistant):
    return ir.async_get(hass).async_get_issue(DOMAIN, ISSUE)


async def init_flow(hass: HomeAssistant, source: str, data: dict | None = None):
    return await hass.config_entries.flow.async_init(DOMAIN, context={"source": source}, data=data)


# ---------------------------------------------------------------------------
# The flow
# ---------------------------------------------------------------------------
async def test_first_flow_creates_only_the_service(hass: HomeAssistant) -> None:
    """With no service entry the first step is a confirmation that creates the service."""
    add_vtherm_entry(hass)
    result = await init_flow(hass, config_entries.SOURCE_USER)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "service"
    assert result.get("data_schema") is None

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Dashboard integration"
    assert result["data"] == {"service": True}
    assert result["result"].unique_id == DOMAIN
    assert quirk_entries(hass) == []


async def test_second_service_attempt_is_dropped(hass: HomeAssistant) -> None:
    """Two flows open on the confirmation: Home Assistant drops the second when the first is done."""
    first = await init_flow(hass, config_entries.SOURCE_USER)
    await init_flow(hass, config_entries.SOURCE_USER)
    await hass.config_entries.flow.async_configure(first["flow_id"], {})
    assert hass.config_entries.flow.async_progress() == []
    assert len(hass.config_entries.async_entries(DOMAIN)) == 1


async def test_flow_starts_the_quirk_steps_once_the_service_exists(hass: HomeAssistant) -> None:
    add_vtherm_entry(hass)
    await add_service_entry(hass)
    result = await init_flow(hass, config_entries.SOURCE_USER)
    assert result["step_id"] == "user"


async def test_import_service(hass: HomeAssistant) -> None:
    """The import of the service creates the entry with no form, once."""
    result = await init_flow(hass, config_entries.SOURCE_IMPORT, {"service": True})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["result"].unique_id == "vtherm_quirks"
    assert service_entry(hass) is result["result"]

    result = await init_flow(hass, config_entries.SOURCE_IMPORT, {"service": True})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


@pytest.mark.parametrize("data", [{}, {"service": False}, {"service": True, "x": 1}, {"foo": "bar"}])
async def test_import_unknown_data_aborts(hass: HomeAssistant, data: dict) -> None:
    result = await init_flow(hass, config_entries.SOURCE_IMPORT, data)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "invalid_import"


async def test_service_options_flow_aborts(hass: HomeAssistant) -> None:
    entry = await add_service_entry(hass, setup=True)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "service_no_options"


# ---------------------------------------------------------------------------
# Setup and unload of the service entry
# ---------------------------------------------------------------------------
async def test_service_setup_does_not_register_the_factory(hass: HomeAssistant) -> None:
    from vtherm_api import VThermAPI

    await add_service_entry(hass, setup=True)
    api = VThermAPI.get_vtherm_api(hass)
    assert api is None or api.get_feature_manager("vtherm_quirks") is None


async def test_unloading_a_quirk_entry_unregisters_the_factory_with_a_service(hass: HomeAssistant) -> None:
    from vtherm_api import VThermAPI

    add_vtherm_entry(hass, "vt1", name="One")
    service = await add_service_entry(hass)
    quirk = quirk_entry("vt1")
    quirk.add_to_hass(hass)
    assert await hass.config_entries.async_setup(quirk.entry_id)
    await hass.async_block_till_done()
    assert service.state is ConfigEntryState.LOADED
    api = VThermAPI.get_vtherm_api(hass)
    assert api.get_feature_manager("vtherm_quirks") is not None

    assert await hass.config_entries.async_unload(quirk.entry_id)
    assert api.get_feature_manager("vtherm_quirks") is None
    assert service.state is ConfigEntryState.LOADED


async def test_unloading_the_service_leaves_the_quirk_entry_loaded(hass: HomeAssistant) -> None:
    add_vtherm_entry(hass, "vt1", name="One")
    service = await add_service_entry(hass)
    quirk = quirk_entry("vt1")
    quirk.add_to_hass(hass)
    assert await hass.config_entries.async_setup(quirk.entry_id)
    await hass.async_block_till_done()
    assert await hass.config_entries.async_unload(service.entry_id)
    assert quirk.state is ConfigEntryState.LOADED


# ---------------------------------------------------------------------------
# service_usable
# ---------------------------------------------------------------------------
async def test_service_usable_by_state(hass: HomeAssistant) -> None:
    assert not service_usable(hass)
    entry = await add_service_entry(hass)
    for state in (ConfigEntryState.NOT_LOADED, ConfigEntryState.LOADED, ConfigEntryState.SETUP_IN_PROGRESS, ConfigEntryState.UNLOAD_IN_PROGRESS):
        entry.mock_state(hass, state)
        assert service_usable(hass), state
    for state in (ConfigEntryState.SETUP_ERROR, ConfigEntryState.SETUP_RETRY, ConfigEntryState.MIGRATION_ERROR, ConfigEntryState.FAILED_UNLOAD):
        entry.mock_state(hass, state)
        assert not service_usable(hass), state
    entry.mock_state(hass, ConfigEntryState.LOADED)
    await hass.config_entries.async_set_disabled_by(entry.entry_id, ConfigEntryDisabler.USER)
    assert not service_usable(hass)


async def test_service_entry_is_never_a_quirk_entry(hass: HomeAssistant) -> None:
    service = await add_service_entry(hass)
    quirk = quirk_entry("vt1")
    quirk.add_to_hass(hass)
    assert service_entry(hass) is service
    assert quirk_entries(hass) == [quirk]


# ---------------------------------------------------------------------------
# The repair
# ---------------------------------------------------------------------------
async def test_updated_installation_gets_the_repair(hass: HomeAssistant) -> None:
    """Quirk entries and no service: the repair exists, the quirk entries are set up as before."""
    add_vtherm_entry(hass, "vt1", name="One")
    quirk = quirk_entry("vt1")
    quirk.add_to_hass(hass)
    assert await hass.config_entries.async_setup(quirk.entry_id)
    await hass.async_block_till_done()
    found = issue(hass)
    assert found is not None
    assert found.is_fixable
    assert found.translation_key == ISSUE
    assert quirk.state is ConfigEntryState.LOADED


async def test_fresh_installation_has_no_repair(hass: HomeAssistant) -> None:
    assert await async_setup_component(hass, DOMAIN, {})
    assert issue(hass) is None
    await add_service_entry(hass, setup=True)
    assert issue(hass) is None


async def test_loading_service_never_creates_the_repair(hass: HomeAssistant) -> None:
    """A start with a service entry that is not loaded yet creates no repair at any moment."""
    add_vtherm_entry(hass, "vt1", name="One")
    await add_service_entry(hass)
    quirk = quirk_entry("vt1")
    quirk.add_to_hass(hass)
    with patch("custom_components.vtherm_quirks.repairs.ir.async_create_issue") as create:
        assert await hass.config_entries.async_setup(quirk.entry_id)
        await hass.async_block_till_done()
    create.assert_not_called()
    assert issue(hass) is None


async def test_removing_the_service_brings_the_repair_back(hass: HomeAssistant) -> None:
    add_vtherm_entry(hass, "vt1", name="One")
    service = await add_service_entry(hass)
    quirk = quirk_entry("vt1")
    quirk.add_to_hass(hass)
    assert await hass.config_entries.async_setup(quirk.entry_id)
    await hass.async_block_till_done()
    assert issue(hass) is None

    await hass.config_entries.async_remove(service.entry_id)
    await hass.async_block_till_done()
    assert issue(hass) is not None

    await hass.config_entries.async_remove(quirk.entry_id)
    await hass.async_block_till_done()
    assert issue(hass) is None


async def test_repeated_sync_creates_one_issue(hass: HomeAssistant) -> None:
    quirk_entry("vt1").add_to_hass(hass)
    for _ in range(3):
        async_sync_service_issue(hass)
    assert [i for i in ir.async_get(hass).issues.values() if i.issue_id == ISSUE] != []
    assert len([i for i in ir.async_get(hass).issues.values() if i.issue_id == ISSUE]) == 1


async def test_disabled_service_creates_the_repair_and_enabling_removes_it(hass: HomeAssistant) -> None:
    add_vtherm_entry(hass, "vt1", name="One")
    service = await add_service_entry(hass)
    quirk = quirk_entry("vt1")
    quirk.add_to_hass(hass)
    assert await hass.config_entries.async_setup(quirk.entry_id)
    await hass.async_block_till_done()

    await hass.config_entries.async_set_disabled_by(service.entry_id, ConfigEntryDisabler.USER)
    await hass.async_block_till_done()
    assert issue(hass) is not None
    assert quirk.state is ConfigEntryState.LOADED

    await hass.config_entries.async_set_disabled_by(service.entry_id, None)
    await hass.async_block_till_done()
    assert service.state is ConfigEntryState.LOADED
    assert issue(hass) is None


async def test_update_with_a_disabled_service_creates_the_repair(hass: HomeAssistant) -> None:
    """Regression: a disabled service entry is not a loading one, even before the first setup."""
    add_vtherm_entry(hass, "vt1", name="One")
    service = await add_service_entry(hass)
    await hass.config_entries.async_set_disabled_by(service.entry_id, ConfigEntryDisabler.USER)
    quirk = quirk_entry("vt1")
    quirk.add_to_hass(hass)
    assert await hass.config_entries.async_setup(quirk.entry_id)
    await hass.async_block_till_done()
    assert issue(hass) is not None


async def test_failed_service_creates_the_repair(hass: HomeAssistant) -> None:
    quirk_entry("vt1").add_to_hass(hass)
    service = await add_service_entry(hass)
    service.mock_state(hass, ConfigEntryState.SETUP_ERROR)
    async_sync_service_issue(hass)
    assert issue(hass) is not None
    service.mock_state(hass, ConfigEntryState.LOADED)
    async_sync_service_issue(hass)
    assert issue(hass) is None


# ---------------------------------------------------------------------------
# The fix
# ---------------------------------------------------------------------------
async def fix(hass: HomeAssistant, hass_client, confirm: bool = True) -> dict:
    assert await async_setup_component(hass, "repairs", {})
    client = await hass_client()
    resp = await client.post("/api/repairs/issues/fix", json={"handler": DOMAIN, "issue_id": ISSUE})
    assert resp.status == 200
    flow = await resp.json()
    assert flow["step_id"] == "confirm"
    if not confirm:
        return flow
    resp = await client.post(f"/api/repairs/issues/fix/{flow['flow_id']}", json={})
    assert resp.status == 200
    return await resp.json()


async def test_fix_creates_the_missing_service(hass: HomeAssistant, hass_client) -> None:
    add_vtherm_entry(hass, "vt1", name="One")
    quirk = quirk_entry("vt1", {"climate.x": {"quirk": "sonoff_trv_zbt", "entities": {}, "options": {}}})
    quirk.add_to_hass(hass)
    assert await hass.config_entries.async_setup(quirk.entry_id)
    await hass.async_block_till_done()
    data_before = dict(quirk.data)
    assert issue(hass) is not None

    result = await fix(hass, hass_client)
    await hass.async_block_till_done()
    assert result["type"] == "create_entry"
    service = service_entry(hass)
    assert service is not None and service.state is ConfigEntryState.LOADED
    assert issue(hass) is None
    # No migration: the quirk entry is unchanged.
    assert dict(quirk.data) == data_before


async def test_fix_enables_a_disabled_service(hass: HomeAssistant, hass_client) -> None:
    add_vtherm_entry(hass, "vt1", name="One")
    service = await add_service_entry(hass, setup=True)
    quirk = quirk_entry("vt1")
    quirk.add_to_hass(hass)
    assert await hass.config_entries.async_setup(quirk.entry_id)
    await hass.config_entries.async_set_disabled_by(service.entry_id, ConfigEntryDisabler.USER)
    await hass.async_block_till_done()
    assert issue(hass) is not None

    result = await fix(hass, hass_client)
    await hass.async_block_till_done()
    assert result["type"] == "create_entry"
    assert service.disabled_by is None
    assert service.state is ConfigEntryState.LOADED
    assert issue(hass) is None


async def test_fix_reloads_a_failed_service(hass: HomeAssistant, hass_client) -> None:
    add_vtherm_entry(hass, "vt1", name="One")
    service = await add_service_entry(hass)
    quirk = quirk_entry("vt1")
    quirk.add_to_hass(hass)
    assert await hass.config_entries.async_setup(quirk.entry_id)
    await hass.async_block_till_done()
    service.mock_state(hass, ConfigEntryState.SETUP_ERROR)
    async_sync_service_issue(hass)
    assert issue(hass) is not None

    result = await fix(hass, hass_client)
    await hass.async_block_till_done()
    assert result["type"] == "create_entry"
    assert service.state is ConfigEntryState.LOADED
    assert issue(hass) is None


async def test_closing_the_fix_without_confirming_changes_nothing(hass: HomeAssistant, hass_client) -> None:
    quirk_entry("vt1").add_to_hass(hass)
    assert await async_setup_component(hass, DOMAIN, {})
    await fix(hass, hass_client, confirm=False)
    assert service_entry(hass) is None
    assert issue(hass) is not None


async def test_fix_aborts_when_the_service_cannot_be_created(hass: HomeAssistant, hass_client) -> None:
    quirk_entry("vt1").add_to_hass(hass)
    assert await async_setup_component(hass, DOMAIN, {})
    with patch("custom_components.vtherm_quirks.repairs.service_usable", return_value=False):
        result = await fix(hass, hass_client)
    assert result["type"] == "abort"
    assert result["reason"] == "service_not_created"
    assert issue(hass) is not None


async def test_fix_of_a_stale_issue_ends_cleanly(hass: HomeAssistant, hass_client) -> None:
    """The issue is still shown but the service works: the fix creates nothing and ends."""
    quirk_entry("vt1").add_to_hass(hass)
    assert await async_setup_component(hass, DOMAIN, {})
    await add_service_entry(hass, setup=True)
    assert issue(hass) is None
    ir.async_create_issue(hass, DOMAIN, ISSUE, is_fixable=True, severity=ir.IssueSeverity.WARNING, translation_key=ISSUE)
    result = await fix(hass, hass_client)
    assert result["type"] == "create_entry"
    assert len(hass.config_entries.async_entries(DOMAIN)) == 2


async def test_adding_the_integration_by_hand_removes_the_repair(hass: HomeAssistant) -> None:
    add_vtherm_entry(hass, "vt1", name="One")
    quirk = quirk_entry("vt1")
    quirk.add_to_hass(hass)
    assert await hass.config_entries.async_setup(quirk.entry_id)
    await hass.async_block_till_done()
    assert issue(hass) is not None

    result = await init_flow(hass, config_entries.SOURCE_USER)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert issue(hass) is None


async def test_translation_files_have_the_same_keys() -> None:
    """The three languages hold every key of the service and its repair."""
    import json
    from pathlib import Path

    root = Path(__file__).parent.parent / "custom_components" / "vtherm_quirks" / "translations"

    def keys(node, prefix=""):
        if isinstance(node, dict):
            for key, value in node.items():
                yield from keys(value, f"{prefix}{key}.")
        else:
            yield prefix

    sets = {lang: set(keys(json.loads((root / f"{lang}.json").read_text(encoding="utf-8")))) for lang in ("en", "fr", "de")}
    assert sets["fr"] == sets["en"]
    assert sets["de"] == sets["en"]
    assert "issues.dashboard_service_missing.fix_flow.abort.service_not_created." in sets["en"]
