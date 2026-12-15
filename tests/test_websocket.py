"""Tests of the websocket commands."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.config_entries import ConfigEntryDisabler, ConfigEntryState
from homeassistant.core import HomeAssistant
from pytest_homeassistant.common import MockConfigEntry

from custom_components.vtherm_quirks.const import DOMAIN
from custom_components.vtherm_quirks.quirk_config import find_quirk_entry

from .common import VTHERM_ENTRY_ID, FakeRuntime, add_device, add_service_entry, add_vtherm_entry

ROLES = ("heating_position", "idle_position", "external_temperature", "sensor_select")
SECOND = "climate.second"
COMMANDS = ("list", "thermostat", "candidates", "describe", "create", "update", "delete", "status")


@pytest.fixture
async def setup(hass: HomeAssistant):
    found = add_device(hass, "z2m")
    vtherm = add_vtherm_entry(hass, underlying_entity_ids=[found["climate"], SECOND])
    service = await add_service_entry(hass, setup=True)
    return found, vtherm, service


@pytest.fixture
async def ws(hass: HomeAssistant, hass_ws_client, setup):
    return await hass_ws_client(hass)


async def call(ws, command: str, **fields) -> dict:
    await ws.send_json({"id": call.counter, "type": f"vtherm_quirks/{command}", **fields})
    call.counter += 1
    return await ws.receive_json()


call.counter = 1


def quirk_fields(found: dict, **options) -> dict:
    return {"entities": {role: found[role] for role in ROLES}, "options": options}


async def create(ws, found, underlying=None, **options) -> dict:
    return await call(ws, "create", vtherm_id=VTHERM_ENTRY_ID, underlying=underlying or found["climate"], quirk="sonoff_trv_zbt", **quirk_fields(found, **options))


# ---------------------------------------------------------------------------
# Access and registration
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("command", COMMANDS)
async def test_non_administrator_is_refused(hass: HomeAssistant, hass_ws_client, hass_read_only_access_token, setup, command: str) -> None:
    ws = await hass_ws_client(hass, hass_read_only_access_token)
    fields = {"vtherm_id": VTHERM_ENTRY_ID, "underlying": "climate.x", "quirk": "sonoff_trv_zbt", "revision": "r"}
    wanted = {
        "list": {},
        "thermostat": {"vtherm_id": VTHERM_ENTRY_ID},
        "candidates": {"vtherm_id": VTHERM_ENTRY_ID},
        "describe": {"quirk": "sonoff_trv_zbt"},
        "status": {"vtherm_id": VTHERM_ENTRY_ID},
        "create": {k: fields[k] for k in ("vtherm_id", "underlying", "quirk")},
        "update": {k: fields[k] for k in ("vtherm_id", "underlying", "revision")},
        "delete": {k: fields[k] for k in ("vtherm_id", "underlying", "revision")},
    }[command]
    result = await call(ws, command, **wanted)
    assert result["success"] is False
    assert result["error"]["code"] == "unauthorized"
    assert find_quirk_entry(hass, VTHERM_ENTRY_ID) is None


async def test_administrator_is_accepted(ws) -> None:
    result = await call(ws, "thermostat", vtherm_id=VTHERM_ENTRY_ID)
    assert result["success"] is True


async def test_registration_twice_answers_once(hass: HomeAssistant, ws, setup) -> None:
    _, _, service = setup
    assert await hass.config_entries.async_reload(service.entry_id)
    await hass.async_block_till_done()
    result = await call(ws, "list")
    assert result["success"] is True
    assert hass.data[DOMAIN]["commands_registered"] is True


async def test_service_removed_or_disabled_gives_service_unavailable(hass: HomeAssistant, ws, setup) -> None:
    _, _, service = setup
    await hass.config_entries.async_set_disabled_by(service.entry_id, ConfigEntryDisabler.USER)
    for command, fields in (("list", {}), ("thermostat", {"vtherm_id": VTHERM_ENTRY_ID})):
        result = await call(ws, command, **fields)
        assert result["error"]["code"] == "service_unavailable"
    await hass.config_entries.async_set_disabled_by(service.entry_id, None)
    assert (await call(ws, "list"))["success"] is True
    await hass.config_entries.async_remove(service.entry_id)
    result = await call(ws, "list")
    assert result["error"]["code"] == "service_unavailable"


async def test_unknown_field_and_invalid_language_are_refused(ws) -> None:
    result = await call(ws, "thermostat", vtherm_id=VTHERM_ENTRY_ID, extra="x")
    assert result["error"]["code"] == "invalid_format"
    for language in ("../en", "fr;x", "x" * 40):
        result = await call(ws, "describe", quirk="sonoff_trv_zbt", language=language)
        assert result["error"]["code"] == "invalid_format", language
    assert (await call(ws, "describe", quirk="sonoff_trv_zbt", language="fr"))["success"] is True


async def test_unknown_option_key_is_refused_and_not_stored(hass: HomeAssistant, ws, setup) -> None:
    found, _, _ = setup
    result = await create(ws, found, nope=1)
    assert result["result"]["saved"] is False
    assert result["result"]["errors"] == {"nope": "unknown_option"}
    assert find_quirk_entry(hass, VTHERM_ENTRY_ID) is None


# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------
async def test_thermostat_without_entry(ws, setup) -> None:
    found, _, _ = setup
    result = (await call(ws, "thermostat", vtherm_id=VTHERM_ENTRY_ID))["result"]
    assert result["entry_id"] is None
    assert result["eligible"] is True
    assert result["name"] == "Salon"
    assert [u["underlying"] for u in result["underlyings"]] == [found["climate"], SECOND]
    assert all(u["quirk"] is None for u in result["underlyings"])


async def test_unknown_and_central_thermostat(hass: HomeAssistant, ws) -> None:
    add_vtherm_entry(hass, "vt_central", thermostat_type="thermostat_central_config")
    for vtherm_id in ("nope", "vt_central"):
        result = await call(ws, "thermostat", vtherm_id=vtherm_id)
        assert result["error"]["code"] == "thermostat_not_found"


async def test_thermostat_with_one_quirk(ws, setup) -> None:
    found, _, _ = setup
    await create(ws, found, delta=3)
    result = (await call(ws, "thermostat", vtherm_id=VTHERM_ENTRY_ID))["result"]
    first, second = result["underlyings"]
    assert first["quirk"]["quirk"] == "sonoff_trv_zbt"
    assert first["quirk"]["entities"] == {role: found[role] for role in ROLES}
    assert first["quirk"]["options"]["delta"] == 3
    assert first["quirk"]["options"]["pulse_delay"] == 5
    assert second["quirk"] is None


async def test_list_hides_the_service_entry(hass: HomeAssistant, ws, setup) -> None:
    found, _, _ = setup
    assert (await call(ws, "list"))["result"] == {"thermostats": []}
    await create(ws, found)
    add_vtherm_entry(hass, "vt2", name="Other", underlying_entity_ids=["climate.o"])
    MockConfigEntry(domain=DOMAIN, unique_id="vt2", data={"target_vtherm_unique_id": "vt2", "quirks": {"climate.o": {"quirk": "tuya_tv02", "entities": {}, "options": {}}}}).add_to_hass(hass)
    lines = (await call(ws, "list"))["result"]["thermostats"]
    assert sorted((line["vtherm_id"], line["name"], line["count"]) for line in lines) == [("vt2", "Other", 1), (VTHERM_ENTRY_ID, "Salon", 1)]


async def test_candidates(ws, setup) -> None:
    found, _, _ = setup
    result = (await call(ws, "candidates", vtherm_id=VTHERM_ENTRY_ID))["result"]
    assert result["eligible"] is True
    assert result["underlyings"][0]["detected"] == "sonoff_trv_zbt"


async def test_candidates_of_a_switch(hass: HomeAssistant, ws) -> None:
    add_vtherm_entry(hass, "vt_switch", thermostat_type="thermostat_over_switch")
    result = (await call(ws, "candidates", vtherm_id="vt_switch"))["result"]
    assert result["eligible"] is False and result["underlyings"] == []


async def test_describe_one_quirk_or_a_thermostat(ws) -> None:
    one = (await call(ws, "describe", quirk="sonoff_trv_zbt"))["result"]["quirks"]
    assert [q["quirk"] for q in one] == ["sonoff_trv_zbt"]
    many = (await call(ws, "describe", vtherm_id=VTHERM_ENTRY_ID, language="fr"))["result"]["quirks"]
    assert "sonoff_trv_zbt" in [q["quirk"] for q in many]
    assert (await call(ws, "describe"))["error"]["code"] == "invalid_format"
    assert (await call(ws, "describe", quirk="nope"))["error"]["code"] == "quirk_not_compatible"


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------
async def test_create_first_quirk_goes_through_the_import_step(hass: HomeAssistant, ws, setup) -> None:
    found, _, _ = setup
    result = (await create(ws, found, delta=3))["result"]
    assert result["saved"] is True and result["changed"] is True and result["reload_scheduled"] is True
    assert result["thermostat"]["entry_id"] == find_quirk_entry(hass, VTHERM_ENTRY_ID).entry_id
    assert find_quirk_entry(hass, VTHERM_ENTRY_ID).unique_id == VTHERM_ENTRY_ID


async def test_create_errors(hass: HomeAssistant, ws, setup) -> None:
    found, _, _ = setup
    await create(ws, found)
    assert (await create(ws, found))["error"]["code"] == "already_configured"
    result = await call(ws, "create", vtherm_id=VTHERM_ENTRY_ID, underlying="climate.other", quirk="sonoff_trv_zbt", **quirk_fields(found))
    assert result["error"]["code"] == "underlying_not_found"
    result = await call(ws, "create", vtherm_id=VTHERM_ENTRY_ID, underlying=SECOND, quirk="nope")
    assert result["error"]["code"] == "quirk_not_compatible"
    add_vtherm_entry(hass, "vt_switch", thermostat_type="thermostat_over_switch", underlying_entity_ids=["switch.x"])
    result = await call(ws, "create", vtherm_id="vt_switch", underlying="switch.x", quirk="sonoff_trv_zbt")
    assert result["error"]["code"] == "not_eligible"
    result = await call(ws, "create", vtherm_id="nope", underlying=SECOND, quirk="sonoff_trv_zbt")
    assert result["error"]["code"] == "thermostat_not_found"


async def test_field_errors_are_a_result(ws, setup) -> None:
    found, _, _ = setup
    bad = quirk_fields(found, delta=99)
    bad["entities"]["heating_position"] = "sensor.x"
    result = (await call(ws, "create", vtherm_id=VTHERM_ENTRY_ID, underlying=found["climate"], quirk="sonoff_trv_zbt", **bad))["result"]
    assert result["saved"] is False
    assert result["errors"] == {"delta": "invalid", "entities.heating_position": "invalid_domain"}


async def test_update_and_stale_revision(hass: HomeAssistant, ws, setup) -> None:
    found, _, _ = setup
    await create(ws, found)
    revision = (await call(ws, "thermostat", vtherm_id=VTHERM_ENTRY_ID))["result"]["revision"]
    result = await call(ws, "update", vtherm_id=VTHERM_ENTRY_ID, underlying=found["climate"], revision=revision, **quirk_fields(found, delta=4))
    assert result["result"]["saved"] and result["result"]["thermostat"]["revision"] != revision
    assert find_quirk_entry(hass, VTHERM_ENTRY_ID).data["quirks"][found["climate"]]["options"]["delta"] == 4
    stale = await call(ws, "update", vtherm_id=VTHERM_ENTRY_ID, underlying=found["climate"], revision=revision, **quirk_fields(found, delta=5))
    assert stale["error"]["code"] == "stale_revision"
    assert find_quirk_entry(hass, VTHERM_ENTRY_ID).data["quirks"][found["climate"]]["options"]["delta"] == 4
    # The current state is still readable after the refusal.
    assert (await call(ws, "thermostat", vtherm_id=VTHERM_ENTRY_ID))["result"]["underlyings"][0]["quirk"]["options"]["delta"] == 4
    result = await call(ws, "update", vtherm_id=VTHERM_ENTRY_ID, underlying=SECOND, revision="x", **quirk_fields(found))
    assert result["error"]["code"] == "quirk_not_configured"


async def test_update_reloads_the_vtherm_through_the_listener(hass: HomeAssistant, ws, setup) -> None:
    found, vtherm, _ = setup
    vtherm.mock_state(hass, ConfigEntryState.LOADED)
    await create(ws, found)
    await hass.async_block_till_done()
    revision = (await call(ws, "thermostat", vtherm_id=VTHERM_ENTRY_ID))["result"]["revision"]
    with patch.object(hass.config_entries, "async_reload", new=AsyncMock(return_value=True)) as reload:
        await call(ws, "update", vtherm_id=VTHERM_ENTRY_ID, underlying=found["climate"], revision=revision, **quirk_fields(found, delta=4))
        await hass.async_block_till_done()
        assert [c.args[0] for c in reload.call_args_list] == [VTHERM_ENTRY_ID]
        reload.reset_mock()
        revision = (await call(ws, "thermostat", vtherm_id=VTHERM_ENTRY_ID))["result"]["revision"]
        result = await call(ws, "update", vtherm_id=VTHERM_ENTRY_ID, underlying=found["climate"], revision=revision, **quirk_fields(found, delta=4.0))
        await hass.async_block_till_done()
        assert result["result"]["changed"] is False and result["result"]["reload_scheduled"] is False
        reload.assert_not_called()


async def test_delete_one_then_the_last(hass: HomeAssistant, ws, setup) -> None:
    found, _, service = setup
    await create(ws, found)
    await create(ws, found, SECOND)
    revision = (await call(ws, "thermostat", vtherm_id=VTHERM_ENTRY_ID))["result"]["revision"]
    result = await call(ws, "delete", vtherm_id=VTHERM_ENTRY_ID, underlying=SECOND, revision=revision)
    assert result["result"]["saved"] is True
    assert set(find_quirk_entry(hass, VTHERM_ENTRY_ID).data["quirks"]) == {found["climate"]}
    revision = result["result"]["thermostat"]["revision"]
    result = await call(ws, "delete", vtherm_id=VTHERM_ENTRY_ID, underlying=found["climate"], revision=revision)
    assert result["result"]["thermostat"]["entry_id"] is None
    assert find_quirk_entry(hass, VTHERM_ENTRY_ID) is None
    assert service.state is ConfigEntryState.LOADED
    assert (await call(ws, "list"))["success"] is True


async def test_two_creates_at_once(hass: HomeAssistant, ws, setup) -> None:
    found, _, _ = setup
    # One connection answers in order: send both, then read both.
    await ws.send_json({"id": 900, "type": "vtherm_quirks/create", "vtherm_id": VTHERM_ENTRY_ID, "underlying": found["climate"], "quirk": "sonoff_trv_zbt", **quirk_fields(found)})
    await ws.send_json({"id": 901, "type": "vtherm_quirks/create", "vtherm_id": VTHERM_ENTRY_ID, "underlying": SECOND, "quirk": "sonoff_trv_zbt", **quirk_fields(found)})
    answers = {msg["id"]: msg for msg in [await ws.receive_json(), await ws.receive_json()]}
    assert answers[900]["result"]["saved"] and answers[901]["result"]["saved"]
    assert set(find_quirk_entry(hass, VTHERM_ENTRY_ID).data["quirks"]) == {found["climate"], SECOND}


# ---------------------------------------------------------------------------
# Status
# ---------------------------------------------------------------------------
async def test_status_of_a_thermostat_not_started(ws, setup) -> None:
    found, _, _ = setup
    await create(ws, found)
    result = (await call(ws, "status", vtherm_id=VTHERM_ENTRY_ID))["result"]
    assert result["started"] is False
    assert result["quirks"] == [{"underlying": found["climate"], "state": "not_started"}]
    assert result["alerts"] == []


async def test_status_lists_the_entry_alert_of_an_unknown_quirk(hass: HomeAssistant, ws, setup) -> None:
    found, _, _ = setup
    MockConfigEntry(
        domain=DOMAIN,
        unique_id=VTHERM_ENTRY_ID,
        data={"target_vtherm_unique_id": VTHERM_ENTRY_ID, "quirks": {found["climate"]: {"quirk": "gone", "entities": {}, "options": {}}}},
    ).add_to_hass(hass)
    result = (await call(ws, "status", vtherm_id=VTHERM_ENTRY_ID, language="fr"))["result"]
    assert [a["key"] for a in result["alerts"]] == ["unknown_quirk"]
    alert = result["alerts"][0]
    assert alert["title"] == "Quirk inconnu"
    assert "gone" in alert["description"] and "Salon" in alert["description"]
    assert "{" not in alert["description"]


class FakeVtherm:
    """A climate entity that hosts the manager of the plugin."""

    def __init__(self, manager) -> None:
        self.unique_id = VTHERM_ENTRY_ID
        self._manager = manager

    def get_feature_manager(self, name: str):
        return self._manager


async def test_status_of_a_running_quirk_with_an_alert(hass: HomeAssistant, ws, setup) -> None:
    from custom_components.vtherm_quirks.manager import QuirksManager

    found, _, _ = setup
    await create(ws, found)
    # The entity of the heating position is disabled: the quirk reports `entity_disabled`.
    from homeassistant.helpers import entity_registry as er

    er.async_get(hass).async_update_entity(found["heating_position"], disabled_by=er.RegistryEntryDisabler.USER)
    manager = QuirksManager(FakeRuntime(hass, unique_id=VTHERM_ENTRY_ID, entry_infos=hass.config_entries.async_get_entry(VTHERM_ENTRY_ID).data | {"underlying_entity_ids": [found["climate"], SECOND]}))
    manager.post_init(hass.config_entries.async_get_entry(VTHERM_ENTRY_ID).data)
    assert manager.state_of(found["climate"]) == "not_started"
    await manager.start_listening()
    assert manager.state_of(found["climate"]) == "running"
    assert manager.state_of(SECOND) == "ignored"
    entity = FakeVtherm(manager)
    hass.data["climate"] = type("Component", (), {"entities": [entity]})()
    result = (await call(ws, "status", vtherm_id=VTHERM_ENTRY_ID, language="fr"))["result"]
    assert result["started"] is True
    assert result["quirks"] == [{"underlying": found["climate"], "state": "running"}]
    keys = [a["key"] for a in result["alerts"]]
    assert "entity_disabled" in keys
    alert = next(a for a in result["alerts"] if a["key"] == "entity_disabled")
    assert alert["title"] == "Entit\u00e9 d\u00e9sactiv\u00e9e"
    assert found["heating_position"] in alert["description"]
    english = (await call(ws, "status", vtherm_id=VTHERM_ENTRY_ID, language="en"))["result"]
    assert next(a for a in english["alerts"] if a["key"] == "entity_disabled")["title"] == "Entity disabled"
    manager.stop_listening()
    await hass.async_block_till_done()


async def test_two_status_requests_at_once_are_both_answered(ws, setup) -> None:
    for id_ in (950, 951):
        await ws.send_json({"id": id_, "type": "vtherm_quirks/status", "vtherm_id": VTHERM_ENTRY_ID})
    answers = [await asyncio.wait_for(ws.receive_json(), 5) for _ in range(2)]
    assert {a["id"] for a in answers} == {950, 951}
    assert answers[0]["result"] == answers[1]["result"]
