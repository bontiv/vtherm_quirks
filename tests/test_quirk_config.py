"""Tests of the services shared by the flows and the websocket commands."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.core import HomeAssistant

from custom_components.vtherm_quirks.const import DOMAIN
from custom_components.vtherm_quirks.quirk_config import (
    QuirkConfigError,
    async_apply_changes,
    async_create_quirk,
    async_delete_quirk,
    async_update_quirk,
    entry_revision,
    find_quirk_entry,
    get_candidates,
    get_thermostat,
    quirks_revision,
    validate_quirk_conf,
)

from .common import CLIMATE, VTHERM_ENTRY_ID, add_device, add_service_entry, add_vtherm_entry

ROLES = ("heating_position", "idle_position", "external_temperature", "sensor_select")
SECOND = "climate.second"


def zbt_conf(found: dict[str, str], **options) -> dict:
    return {"quirk": "sonoff_trv_zbt", "entities": {role: found[role] for role in ROLES}, "options": options}


@pytest.fixture
async def setup(hass: HomeAssistant):
    """A thermostat over a Sonoff TRV-ZBT, and the service entry."""
    found = add_device(hass, "z2m")
    vtherm = add_vtherm_entry(hass, underlying_entity_ids=[found["climate"], SECOND])
    await add_service_entry(hass, setup=True)
    return found, vtherm


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------
async def test_valid_conf_is_resolved(hass: HomeAssistant, setup) -> None:
    found, vtherm = setup
    clean, errors = validate_quirk_conf(hass, vtherm, found["climate"], zbt_conf(found, delta=3))
    assert errors == {}
    assert clean["quirk"] == "sonoff_trv_zbt"
    assert clean["options"]["delta"] == 3
    assert clean["options"]["pulse_delay"] == 5  # default filled


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ({"entities": {"heating_position": "sensor.wrong"}}, {"entities.heating_position": "invalid_domain"}),
        ({"entities": {"heating_position": "not an entity"}}, {"entities.heating_position": "invalid_entity"}),
        ({"entities": {"heating_position": ""}}, {"entities.heating_position": "required"}),
        ({"options": {"delta": 99}}, {"delta": "invalid"}),
        ({"options": {"nope": 1}}, {"nope": "unknown_option"}),
        ({"entities": {"nope": "number.x"}}, {"entities.nope": "unknown_role"}),
    ],
)
async def test_field_errors(hass: HomeAssistant, setup, change: dict, expected: dict) -> None:
    found, vtherm = setup
    conf = zbt_conf(found)
    for key, value in change.items():
        conf[key] = {**conf[key], **value}
    _, errors = validate_quirk_conf(hass, vtherm, found["climate"], conf)
    assert expected.items() <= errors.items()


async def test_several_faulty_fields_are_all_reported(hass: HomeAssistant, setup) -> None:
    found, vtherm = setup
    conf = zbt_conf(found, delta=99)
    conf["entities"]["idle_position"] = "light.x"
    _, errors = validate_quirk_conf(hass, vtherm, found["climate"], conf)
    assert set(errors) == {"delta", "entities.idle_position"}


async def test_not_compatible_and_unknown_underlying(hass: HomeAssistant, setup) -> None:
    found, vtherm = setup
    with pytest.raises(QuirkConfigError) as err:
        validate_quirk_conf(hass, vtherm, found["climate"], {"quirk": "nope"})
    assert err.value.code == "quirk_not_compatible"
    with pytest.raises(QuirkConfigError) as err:
        validate_quirk_conf(hass, vtherm, "climate.other", zbt_conf(found))
    assert err.value.code == "underlying_not_found"
    # A quirk that needs the direct valve control, on a thermostat without it.
    plain = add_vtherm_entry(hass, "vt_plain", auto_regulation_mode="auto_regulation_none", underlying_entity_ids=[found["climate"]])
    with pytest.raises(QuirkConfigError) as err:
        validate_quirk_conf(hass, plain, found["climate"], zbt_conf(found))
    assert err.value.code == "quirk_not_compatible"


async def test_central_configuration_is_refused(hass: HomeAssistant, setup) -> None:
    add_vtherm_entry(hass, "vt_central", thermostat_type="thermostat_central_config")
    with pytest.raises(QuirkConfigError) as err:
        get_thermostat(hass, "vt_central")
    assert err.value.code == "thermostat_not_found"
    with pytest.raises(QuirkConfigError):
        get_thermostat(hass, "unknown")


# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------
async def test_candidates_detect_and_discover(hass: HomeAssistant, setup) -> None:
    found, _ = setup
    result = get_candidates(hass, VTHERM_ENTRY_ID)
    assert result["eligible"] is True
    first = result["underlyings"][0]
    assert first["underlying"] == found["climate"]
    assert first["detected"] == "sonoff_trv_zbt"
    zbt = next(q for q in first["quirks"] if q["quirk"] == "sonoff_trv_zbt")
    assert zbt["detected"] is True
    assert {role: zbt["entities"][role] for role in ROLES} == {role: found[role] for role in ROLES}
    other = next(q for q in first["quirks"] if q["quirk"] == "honeywell_evohome")
    assert other["detected"] is False
    assert result["underlyings"][1]["detected"] is None


async def test_candidates_of_a_zha_device(hass: HomeAssistant) -> None:
    found = add_device(hass, "zha")
    add_vtherm_entry(hass, underlying_entity_ids=[found["climate"]])
    result = get_candidates(hass, VTHERM_ENTRY_ID)
    zbt = next(q for q in result["underlyings"][0]["quirks"] if q["quirk"] == "sonoff_trv_zbt")
    assert zbt["entities"]["sensor_select"] == found["sensor_select"]


async def test_thermostat_over_a_switch_has_no_candidate(hass: HomeAssistant) -> None:
    add_vtherm_entry(hass, thermostat_type="thermostat_over_switch")
    result = get_candidates(hass, VTHERM_ENTRY_ID)
    assert result == {"vtherm_id": VTHERM_ENTRY_ID, "eligible": False, "underlyings": []}
    assert get_thermostat(hass, VTHERM_ENTRY_ID)["eligible"] is False


async def test_thermostat_without_entry_reads_as_empty(hass: HomeAssistant, setup) -> None:
    found, _ = setup
    state = get_thermostat(hass, VTHERM_ENTRY_ID)
    assert state["entry_id"] is None
    assert state["revision"] == quirks_revision({})
    assert [u["underlying"] for u in state["underlyings"]] == [found["climate"], SECOND]
    assert all(u["quirk"] is None for u in state["underlyings"])


# ---------------------------------------------------------------------------
# Revision
# ---------------------------------------------------------------------------
async def test_revision_is_computed_on_the_resolved_configuration() -> None:
    stored = {"u": {"quirk": "sonoff_trv_zbt", "entities": {"a": "number.a", "b": ""}, "options": {"delta": 3.0}}}
    same = {"u": {"quirk": "sonoff_trv_zbt", "entities": {"a": "number.a"}, "options": {"delta": 3}}}
    filled = {"u": {"quirk": "sonoff_trv_zbt", "entities": {"a": "number.a"}, "options": {"delta": 3, "pulse_delay": 5}}}
    other = {"u": {"quirk": "sonoff_trv_zbt", "entities": {"a": "number.a"}, "options": {"delta": 4}}}
    assert quirks_revision(stored) == quirks_revision(same) == quirks_revision(filled)
    assert quirks_revision(stored) != quirks_revision(other)
    assert quirks_revision(None) == quirks_revision({})


# ---------------------------------------------------------------------------
# Create, update, delete
# ---------------------------------------------------------------------------
async def test_create_makes_the_entry_like_the_flow(hass: HomeAssistant, setup) -> None:
    found, _ = setup
    conf = zbt_conf(found, temperature_source="remote", delta=3.0, pulse_delay=8, hot_step=True, pre_open=20, slam_delay=9)
    result = await async_create_quirk(hass, VTHERM_ENTRY_ID, found["climate"], conf)
    assert result.saved and result.changed
    entry = find_quirk_entry(hass, VTHERM_ENTRY_ID)
    assert entry.unique_id == VTHERM_ENTRY_ID
    assert entry.title == "Salon"
    assert entry.data == {
        "target_vtherm_unique_id": VTHERM_ENTRY_ID,
        "quirks": {found["climate"]: {"quirk": "sonoff_trv_zbt", "entities": conf["entities"], "options": conf["options"]}},
    }


async def test_create_with_field_errors_writes_nothing(hass: HomeAssistant, setup) -> None:
    found, _ = setup
    result = await async_create_quirk(hass, VTHERM_ENTRY_ID, found["climate"], zbt_conf(found, delta=99))
    assert not result.saved
    assert result.errors == {"delta": "invalid"}
    assert find_quirk_entry(hass, VTHERM_ENTRY_ID) is None


async def test_create_on_a_thermostat_without_quirk_is_not_eligible(hass: HomeAssistant, setup) -> None:
    add_vtherm_entry(hass, "vt_switch", thermostat_type="thermostat_over_switch", underlying_entity_ids=["switch.x"])
    with pytest.raises(QuirkConfigError) as err:
        await async_create_quirk(hass, "vt_switch", "switch.x", {"quirk": "sonoff_trv_zbt"})
    assert err.value.code == "not_eligible"


async def test_second_quirk_keeps_the_first(hass: HomeAssistant, setup) -> None:
    found, _ = setup
    await async_create_quirk(hass, VTHERM_ENTRY_ID, found["climate"], zbt_conf(found))
    first = dict(find_quirk_entry(hass, VTHERM_ENTRY_ID).data["quirks"][found["climate"]])
    result = await async_create_quirk(hass, VTHERM_ENTRY_ID, SECOND, zbt_conf(found))
    assert result.saved and result.changed
    quirks = find_quirk_entry(hass, VTHERM_ENTRY_ID).data["quirks"]
    assert set(quirks) == {found["climate"], SECOND}
    assert quirks[found["climate"]] == first


async def test_create_on_a_configured_underlying_is_refused(hass: HomeAssistant, setup) -> None:
    found, _ = setup
    await async_create_quirk(hass, VTHERM_ENTRY_ID, found["climate"], zbt_conf(found))
    with pytest.raises(QuirkConfigError) as err:
        await async_create_quirk(hass, VTHERM_ENTRY_ID, found["climate"], zbt_conf(found))
    assert err.value.code == "already_configured"


async def test_two_creates_at_once_without_entry_both_succeed(hass: HomeAssistant, setup) -> None:
    found, _ = setup
    results = await asyncio.gather(
        async_create_quirk(hass, VTHERM_ENTRY_ID, found["climate"], zbt_conf(found)),
        async_create_quirk(hass, VTHERM_ENTRY_ID, SECOND, zbt_conf(found)),
    )
    assert all(result.saved for result in results)
    assert set(find_quirk_entry(hass, VTHERM_ENTRY_ID).data["quirks"]) == {found["climate"], SECOND}
    assert len(hass.config_entries.async_entries(DOMAIN)) == 2  # the service and one quirk entry


async def test_two_creates_for_the_same_underlying_give_one_error(hass: HomeAssistant, setup) -> None:
    found, _ = setup
    results = await asyncio.gather(
        async_create_quirk(hass, VTHERM_ENTRY_ID, found["climate"], zbt_conf(found)),
        async_create_quirk(hass, VTHERM_ENTRY_ID, found["climate"], zbt_conf(found)),
        return_exceptions=True,
    )
    assert sum(1 for r in results if not isinstance(r, Exception)) == 1
    errors = [r for r in results if isinstance(r, QuirkConfigError)]
    assert [e.code for e in errors] == ["already_configured"]


async def test_create_retries_as_an_add_when_the_entry_appeared_outside_the_lock(hass: HomeAssistant, setup) -> None:
    """A flow outside the lock created the entry between the read and the import: the service adds to it."""
    found, _ = setup
    await async_create_quirk(hass, VTHERM_ENTRY_ID, found["climate"], zbt_conf(found))
    real_find = find_quirk_entry
    calls = {"n": 0}

    def hidden_once(hass_, vtherm_id):
        calls["n"] += 1
        return None if calls["n"] == 1 else real_find(hass_, vtherm_id)

    with patch("custom_components.vtherm_quirks.quirk_config.find_quirk_entry", side_effect=hidden_once):
        result = await async_create_quirk(hass, VTHERM_ENTRY_ID, SECOND, zbt_conf(found))
    assert result.saved and result.changed
    assert set(real_find(hass, VTHERM_ENTRY_ID).data["quirks"]) == {found["climate"], SECOND}


async def test_update_changes_an_option_and_returns_the_new_revision(hass: HomeAssistant, setup) -> None:
    found, _ = setup
    await async_create_quirk(hass, VTHERM_ENTRY_ID, found["climate"], zbt_conf(found))
    revision = get_thermostat(hass, VTHERM_ENTRY_ID)["revision"]
    result = await async_update_quirk(hass, VTHERM_ENTRY_ID, found["climate"], zbt_conf(found, delta=4), revision)
    assert result.saved and result.changed
    entry = find_quirk_entry(hass, VTHERM_ENTRY_ID)
    assert entry.data["quirks"][found["climate"]]["options"]["delta"] == 4
    assert entry.data["quirks"][found["climate"]]["quirk"] == "sonoff_trv_zbt"
    assert get_thermostat(hass, VTHERM_ENTRY_ID)["revision"] != revision


async def test_update_with_the_old_revision_is_refused(hass: HomeAssistant, setup) -> None:
    found, _ = setup
    await async_create_quirk(hass, VTHERM_ENTRY_ID, found["climate"], zbt_conf(found))
    revision = get_thermostat(hass, VTHERM_ENTRY_ID)["revision"]
    first, second = await asyncio.gather(
        async_update_quirk(hass, VTHERM_ENTRY_ID, found["climate"], zbt_conf(found, delta=4), revision),
        async_update_quirk(hass, VTHERM_ENTRY_ID, found["climate"], zbt_conf(found, delta=5), revision),
        return_exceptions=True,
    )
    assert first.saved
    assert isinstance(second, QuirkConfigError) and second.code == "stale_revision"
    entry = find_quirk_entry(hass, VTHERM_ENTRY_ID)
    assert entry.data["quirks"][found["climate"]]["options"]["delta"] == 4


async def test_update_with_equal_values_is_not_a_change(hass: HomeAssistant, setup) -> None:
    """1 and 1.0 are the same value: nothing is written and the thermostat is not reloaded."""
    found, _ = setup
    await async_create_quirk(hass, VTHERM_ENTRY_ID, found["climate"], zbt_conf(found, delta=3.0))
    entry = find_quirk_entry(hass, VTHERM_ENTRY_ID)
    with patch.object(hass.config_entries, "async_update_entry") as update, patch.object(hass.config_entries, "async_reload", new=AsyncMock()) as reload:
        result = await async_update_quirk(hass, VTHERM_ENTRY_ID, found["climate"], zbt_conf(found, delta=3), entry_revision(entry))
        await hass.async_block_till_done()
    assert result.saved and not result.changed
    update.assert_not_called()
    reload.assert_not_called()


async def test_update_of_an_unconfigured_underlying(hass: HomeAssistant, setup) -> None:
    found, _ = setup
    with pytest.raises(QuirkConfigError) as err:
        await async_update_quirk(hass, VTHERM_ENTRY_ID, found["climate"], zbt_conf(found))
    assert err.value.code == "quirk_not_configured"
    await async_create_quirk(hass, VTHERM_ENTRY_ID, found["climate"], zbt_conf(found))
    with pytest.raises(QuirkConfigError) as err:
        await async_delete_quirk(hass, VTHERM_ENTRY_ID, SECOND)
    assert err.value.code == "quirk_not_configured"


async def test_update_with_field_errors_writes_nothing(hass: HomeAssistant, setup) -> None:
    found, _ = setup
    await async_create_quirk(hass, VTHERM_ENTRY_ID, found["climate"], zbt_conf(found))
    before = dict(find_quirk_entry(hass, VTHERM_ENTRY_ID).data)
    result = await async_update_quirk(hass, VTHERM_ENTRY_ID, found["climate"], zbt_conf(found, delta=99))
    assert not result.saved and result.errors == {"delta": "invalid"}
    assert dict(find_quirk_entry(hass, VTHERM_ENTRY_ID).data) == before


async def test_delete_one_of_two_keeps_the_entry(hass: HomeAssistant, setup) -> None:
    found, _ = setup
    await async_create_quirk(hass, VTHERM_ENTRY_ID, found["climate"], zbt_conf(found))
    await async_create_quirk(hass, VTHERM_ENTRY_ID, SECOND, zbt_conf(found))
    result = await async_delete_quirk(hass, VTHERM_ENTRY_ID, SECOND)
    assert result.saved and result.changed
    assert set(find_quirk_entry(hass, VTHERM_ENTRY_ID).data["quirks"]) == {found["climate"]}


async def test_delete_the_last_quirk_removes_only_its_entry_and_reloads_the_vtherm_once(hass: HomeAssistant, setup) -> None:
    found, vtherm = setup
    from homeassistant.config_entries import ConfigEntryState

    vtherm.mock_state(hass, ConfigEntryState.LOADED)
    await async_create_quirk(hass, VTHERM_ENTRY_ID, found["climate"], zbt_conf(found))
    await hass.async_block_till_done()
    with patch.object(hass.config_entries, "async_reload", new=AsyncMock(return_value=True)) as reload:
        result = await async_delete_quirk(hass, VTHERM_ENTRY_ID, found["climate"])
        await hass.async_block_till_done()
    assert result.saved
    assert find_quirk_entry(hass, VTHERM_ENTRY_ID) is None
    assert [call.args[0] for call in reload.call_args_list] == [VTHERM_ENTRY_ID]
    service = hass.config_entries.async_entries(DOMAIN)
    assert len(service) == 1 and service[0].state is ConfigEntryState.LOADED
    assert get_thermostat(hass, VTHERM_ENTRY_ID)["entry_id"] is None


async def test_update_of_an_entry_read_before_version_0_4(hass: HomeAssistant, setup) -> None:
    """An entry written by the flow without the default options is read and updated."""
    found, _ = setup
    from pytest_homeassistant.common import MockConfigEntry

    MockConfigEntry(
        domain=DOMAIN,
        unique_id=VTHERM_ENTRY_ID,
        data={"target_vtherm_unique_id": VTHERM_ENTRY_ID, "quirks": {found["climate"]: {"quirk": "sonoff_trv_zbt", "entities": zbt_conf(found)["entities"], "options": {"delta": 2.0}}}},
    ).add_to_hass(hass)
    state = get_thermostat(hass, VTHERM_ENTRY_ID)
    assert state["underlyings"][0]["quirk"]["options"]["pulse_delay"] == 5
    result = await async_update_quirk(hass, VTHERM_ENTRY_ID, found["climate"], zbt_conf(found, delta=3), state["revision"])
    assert result.changed


async def test_apply_changes_to_a_removed_entry_writes_nothing(hass: HomeAssistant, setup) -> None:
    found, _ = setup
    await async_create_quirk(hass, VTHERM_ENTRY_ID, found["climate"], zbt_conf(found))
    entry = find_quirk_entry(hass, VTHERM_ENTRY_ID)
    await hass.config_entries.async_remove(entry.entry_id)
    with pytest.raises(QuirkConfigError) as err:
        await async_apply_changes(hass, entry, VTHERM_ENTRY_ID, {SECOND: zbt_conf(found)})
    assert err.value.code == "entry_removed"
    assert find_quirk_entry(hass, VTHERM_ENTRY_ID) is None