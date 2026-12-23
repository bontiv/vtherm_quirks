"""Tests of the config flow and the options flow."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from homeassistant import config_entries
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType, InvalidData
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant.common import MockConfigEntry

from custom_components.vtherm_quirks.const import DOMAIN
from custom_components.vtherm_quirks.quirk_config import quirk_entries

from .common import VTHERM_ENTRY_ID, add_device, add_service_entry, add_vtherm_entry


def suggested(schema, key: str):
    """Suggested value of a field of a form schema."""
    for marker in schema.schema:
        if marker == key:
            return (marker.description or {}).get("suggested_value")
    raise KeyError(key)


def field_keys(schema) -> list[str]:
    return [str(marker) for marker in schema.schema]


async def start_flow(hass: HomeAssistant):
    if not any(entry.data.get("service") for entry in hass.config_entries.async_entries(DOMAIN)):
        await add_service_entry(hass)
    return await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )


@pytest.mark.parametrize("kind", ["z2m", "zha"])
async def test_full_flow_with_detected_quirk(hass: HomeAssistant, kind: str) -> None:
    """The detected quirk is proposed, the entities are prefilled, the entry is created."""
    found = add_device(hass, kind)
    add_vtherm_entry(hass, underlying_entity_ids=[found["climate"]])

    result = await start_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"target_vtherm_unique_id": VTHERM_ENTRY_ID}
    )

    # Quirk step: the detected quirk is the default, the choices are compatible ones only.
    assert result["step_id"] == "quirk"
    schema = result["data_schema"]
    assert schema({}) == {"quirk": "sonoff_trv_zbt"}
    selector_config = next(iter(schema.schema.values())).config
    assert list(selector_config["options"]) == [
        "none",
        "aqara_w600",
        "danfoss_ally",
        "eurotronic_spzb0001",
        "honeywell_evohome",
        "moes_brt100",
        "moes_trv601",
        "sonoff_trv_zbt",
        "sonoff_trvzb",
        "tuya_tv02",
    ]
    assert result["description_placeholders"]["detected"] == "Sonoff TRV-ZBT"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"quirk": "sonoff_trv_zbt"}
    )

    # Entities step: prefilled by the discovery.
    assert result["step_id"] == "entities"
    schema = result["data_schema"]
    for role in ("heating_position", "idle_position", "external_temperature", "sensor_select"):
        assert suggested(schema, role) == found[role]
    entities = {
        role: found[role]
        for role in ("heating_position", "idle_position", "external_temperature", "sensor_select")
    }
    result = await hass.config_entries.flow.async_configure(result["flow_id"], entities)

    # Options step with the defaults of the blueprint.
    assert result["step_id"] == "options"
    assert result["data_schema"]({}) == {
        "temperature_source": "local",
        "delta": 2.0,
        "pulse_delay": 5,
        "hot_step": False,
        "pre_open": 10,
        "slam_delay": 5,
    }
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            "temperature_source": "remote",
            "delta": 3.0,
            "pulse_delay": 8,
            "hot_step": True,
            "pre_open": 20,
            "slam_delay": 9,
        },
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Salon"
    assert result["data"] == {
        "target_vtherm_unique_id": VTHERM_ENTRY_ID,
        "quirks": {
            found["climate"]: {
                "quirk": "sonoff_trv_zbt",
                "entities": entities,
                "options": {
                    "temperature_source": "remote",
                    "delta": 3.0,
                    "pulse_delay": 8,
                    "hot_step": True,
                    "pre_open": 20,
                    "slam_delay": 9,
                },
            }
        },
    }
    assert result["result"].unique_id == VTHERM_ENTRY_ID


async def test_choose_none_aborts(hass: HomeAssistant) -> None:
    """Choosing no quirk for every underlying does not create an entry."""
    found = add_device(hass, "z2m")
    add_vtherm_entry(hass, underlying_entity_ids=[found["climate"]])
    result = await start_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"target_vtherm_unique_id": VTHERM_ENTRY_ID}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"quirk": "none"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "no_quirk_selected"


async def test_no_detection_defaults_to_none(hass: HomeAssistant) -> None:
    """An underlying that is not a known device defaults to no quirk."""
    add_vtherm_entry(hass, underlying_entity_ids=["climate.unknown"])
    result = await start_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"target_vtherm_unique_id": VTHERM_ENTRY_ID}
    )
    assert result["step_id"] == "quirk"
    assert result["data_schema"]({}) == {"quirk": "none"}
    assert result["description_placeholders"]["detected"] == "-"


async def test_each_underlying_has_its_own_quirk_step(hass: HomeAssistant) -> None:
    """Two underlyings give two quirk steps, one entry with only the chosen one."""
    found = add_device(hass, "z2m")
    add_vtherm_entry(
        hass, underlying_entity_ids=["climate.other", found["climate"]]
    )
    result = await start_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"target_vtherm_unique_id": VTHERM_ENTRY_ID}
    )
    assert result["description_placeholders"]["underlying"] == "climate.other"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"quirk": "none"}
    )
    assert result["description_placeholders"]["underlying"] == found["climate"]
    assert result["data_schema"]({}) == {"quirk": "sonoff_trv_zbt"}


async def test_only_compatible_vtherms_are_listed(hass: HomeAssistant) -> None:
    """Switch VTherms and central configuration are not proposed."""
    add_vtherm_entry(hass, "vt_ok", name="Ok")
    add_vtherm_entry(hass, "vt_switch", name="Switch", thermostat_type="thermostat_over_switch")
    add_vtherm_entry(hass, "vt_central", name="Central", thermostat_type="thermostat_central_config")
    result = await start_flow(hass)
    selector_config = next(iter(result["data_schema"].schema.values())).config
    assert [option["value"] for option in selector_config["options"]] == ["vt_ok"]


async def test_abort_without_compatible_vtherm(hass: HomeAssistant) -> None:
    """No compatible VTherm aborts the flow."""
    add_vtherm_entry(hass, thermostat_type="thermostat_over_switch")
    result = await start_flow(hass)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "no_vtherm"


async def test_configured_vtherm_is_not_proposed_again(hass: HomeAssistant) -> None:
    """A VTherm with an entry is excluded."""
    add_vtherm_entry(hass)
    MockConfigEntry(
        domain=DOMAIN,
        unique_id=VTHERM_ENTRY_ID,
        data={"target_vtherm_unique_id": VTHERM_ENTRY_ID, "quirks": {}},
    ).add_to_hass(hass)
    result = await start_flow(hass)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "no_vtherm"


async def test_options_flow_updates_the_entry_and_reloads_only_its_vtherm(
    hass: HomeAssistant,
) -> None:
    """Changing the options reloads the VTherm of the entry and no other."""
    found = add_device(hass, "z2m")
    vtherm = add_vtherm_entry(hass, underlying_entity_ids=[found["climate"]])
    other = add_vtherm_entry(hass, "vt_other", name="Other")
    for entry in (vtherm, other):
        entry.mock_state(hass, ConfigEntryState.LOADED)

    entities = {
        role: found[role]
        for role in ("heating_position", "idle_position", "external_temperature", "sensor_select")
    }
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Salon",
        unique_id=VTHERM_ENTRY_ID,
        data={
            "target_vtherm_unique_id": VTHERM_ENTRY_ID,
            "quirks": {
                found["climate"]: {
                    "quirk": "sonoff_trv_zbt",
                    "entities": entities,
                    "options": {"temperature_source": "local", "delta": 2.0, "pulse_delay": 5, "hot_step": False},
                }
            },
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    with patch.object(
        hass.config_entries, "async_reload", new=AsyncMock(return_value=True)
    ) as reload:
        result = await hass.config_entries.options.async_init(entry.entry_id)
        assert result["step_id"] == "quirk"
        # The stored quirk is the default.
        assert result["data_schema"]({}) == {"quirk": "sonoff_trv_zbt"}
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {"quirk": "sonoff_trv_zbt"}
        )
        assert result["step_id"] == "entities"
        assert suggested(result["data_schema"], "heating_position") == found["heating_position"]
        result = await hass.config_entries.options.async_configure(result["flow_id"], entities)
        assert result["step_id"] == "options"
        assert suggested(result["data_schema"], "delta") == 2.0
        result = await hass.config_entries.options.async_configure(
            result["flow_id"],
            {"temperature_source": "local", "delta": 4.0, "pulse_delay": 5, "hot_step": True},
        )
        assert result["type"] is FlowResultType.CREATE_ENTRY
        await hass.async_block_till_done()

    quirk_conf = entry.data["quirks"][found["climate"]]
    assert quirk_conf["options"]["delta"] == 4.0
    assert quirk_conf["options"]["hot_step"] is True
    reloaded = [call.args[0] for call in reload.call_args_list]
    assert reloaded == [VTHERM_ENTRY_ID]


async def test_options_flow_can_switch_to_none(hass: HomeAssistant) -> None:
    """Removing every quirk through the options flow aborts, the entry must be deleted."""
    found = add_device(hass, "z2m")
    add_vtherm_entry(hass, underlying_entity_ids=[found["climate"]])
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=VTHERM_ENTRY_ID,
        data={
            "target_vtherm_unique_id": VTHERM_ENTRY_ID,
            "quirks": {found["climate"]: {"quirk": "sonoff_trv_zbt", "entities": {}, "options": {}}},
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"quirk": "none"})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "no_quirk_selected"


async def test_incompatible_quirk_is_reported(hass: HomeAssistant) -> None:
    """A stored quirk that does not fit the VTherm anymore is reported."""
    found = add_device(hass, "z2m")
    add_vtherm_entry(
        hass,
        underlying_entity_ids=[found["climate"]],
        auto_regulation_mode="auto_regulation_none",
    )
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=VTHERM_ENTRY_ID,
        data={
            "target_vtherm_unique_id": VTHERM_ENTRY_ID,
            "quirks": {found["climate"]: {"quirk": "sonoff_trv_zbt", "entities": {}, "options": {}}},
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    issue = ir.async_get(hass).async_get_issue(
        DOMAIN, f"{entry.entry_id}_{found['climate']}_incompatible_quirk"
    )
    assert issue is not None


async def test_over_valve_flow_finds_the_eurotronic(hass: HomeAssistant) -> None:
    """over_valve: the device is found from its valve_position number, the roles are discovered."""
    config_entry = MockConfigEntry(domain="mqtt")
    config_entry.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=config_entry.entry_id,
        identifiers={("mqtt", "0x0015bc001b02")},
        manufacturer="Eurotronic",
        model="Comet Zigbee wireless heater thermostat",
        model_id="COZB0001",
    )
    registry = er.async_get(hass)

    def register(domain: str, name: str) -> str:
        return registry.async_get_or_create(
            domain,
            "mqtt",
            f"0x0015bc001b02_{name}_zigbee2mqtt",
            config_entry=config_entry,
            device_id=device.id,
            suggested_object_id=f"comet_{name}",
        ).entity_id

    mode = register("select", "trv_mode")
    position = register("number", "valve_position")
    add_vtherm_entry(
        hass,
        thermostat_type="thermostat_over_valve",
        underlying_entity_ids=[position],
        opening_degree_entity_ids=[],
    )

    result = await start_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"target_vtherm_unique_id": VTHERM_ENTRY_ID}
    )
    assert result["step_id"] == "quirk"
    assert result["data_schema"]({}) == {"quirk": "eurotronic_spzb0001"}
    selector_config = next(iter(result["data_schema"].schema.values())).config
    assert list(selector_config["options"]) == ["none", "eurotronic_spzb0001"]
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"quirk": "eurotronic_spzb0001"}
    )

    assert result["step_id"] == "entities"
    assert suggested(result["data_schema"], "trv_mode") == mode
    assert suggested(result["data_schema"], "valve_position") == position
    entities = {"trv_mode": mode, "valve_position": position}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], entities)

    # The quirk has no option: the entry is created.
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["quirks"] == {
        position: {"quirk": "eurotronic_spzb0001", "entities": entities, "options": {}}
    }


# ---------------------------------------------------------------------------
# Import step, thermostat data
# ---------------------------------------------------------------------------
ROLES = ("heating_position", "idle_position", "external_temperature", "sensor_select")
SECOND = "climate.second"


def zbt(found: dict, **options) -> dict:
    return {
        "quirk": "sonoff_trv_zbt",
        "entities": {role: found[role] for role in ROLES},
        "options": options,
    }


async def import_thermostat(hass: HomeAssistant, data: dict):
    return await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_IMPORT}, data=data
    )


async def test_import_a_thermostat(hass: HomeAssistant) -> None:
    found = add_device(hass, "z2m")
    add_vtherm_entry(hass, underlying_entity_ids=[found["climate"]])
    await add_service_entry(hass)
    result = await import_thermostat(
        hass,
        {
            "target_vtherm_unique_id": VTHERM_ENTRY_ID,
            "quirks": {found["climate"]: zbt(found, delta=3.0)},
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Salon"
    assert result["result"].unique_id == VTHERM_ENTRY_ID
    assert result["data"]["target_vtherm_unique_id"] == VTHERM_ENTRY_ID
    assert result["data"]["quirks"][found["climate"]]["options"]["delta"] == 3.0

    again = await import_thermostat(
        hass,
        {"target_vtherm_unique_id": VTHERM_ENTRY_ID, "quirks": {found["climate"]: zbt(found)}},
    )
    assert again["type"] is FlowResultType.ABORT
    assert again["reason"] == "already_configured"


async def test_import_a_thermostat_without_service_aborts(hass: HomeAssistant) -> None:
    found = add_device(hass, "z2m")
    add_vtherm_entry(hass, underlying_entity_ids=[found["climate"]])
    result = await import_thermostat(
        hass,
        {"target_vtherm_unique_id": VTHERM_ENTRY_ID, "quirks": {found["climate"]: zbt(found)}},
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "service_missing"
    assert not hass.config_entries.async_entries(DOMAIN)


@pytest.mark.parametrize(
    "mutate",
    [
        lambda found, data: data["quirks"][found["climate"]]["options"].update(delta=99),
        lambda found, data: data["quirks"][found["climate"]]["entities"].update(heating_position="sensor.x"),
        lambda found, data: data.update(quirks={}),
        lambda found, data: data.update(target_vtherm_unique_id="unknown"),
    ],
)
async def test_import_invalid_data_aborts(hass: HomeAssistant, mutate) -> None:
    found = add_device(hass, "z2m")
    add_vtherm_entry(hass, underlying_entity_ids=[found["climate"]])
    await add_service_entry(hass)
    data = {"target_vtherm_unique_id": VTHERM_ENTRY_ID, "quirks": {found["climate"]: zbt(found)}}
    mutate(found, data)
    result = await import_thermostat(hass, data)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "invalid_import"
    assert len(hass.config_entries.async_entries(DOMAIN)) == 1


async def test_user_flow_refuses_a_wrong_entity_domain(hass: HomeAssistant) -> None:
    """The entity selectors of the flow refuse what the services refuse: nothing is stored."""
    found = add_device(hass, "z2m")
    add_vtherm_entry(hass, underlying_entity_ids=[found["climate"]])
    result = await start_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"target_vtherm_unique_id": VTHERM_ENTRY_ID}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"quirk": "sonoff_trv_zbt"})
    entities = {role: found[role] for role in ROLES} | {"heating_position": "sensor.wrong"}
    with pytest.raises(InvalidData):
        await hass.config_entries.flow.async_configure(result["flow_id"], entities)
    assert not quirk_entries(hass)


# ---------------------------------------------------------------------------
# Options flow: only what the user changed is written
# ---------------------------------------------------------------------------
async def options_entry(hass: HomeAssistant, underlyings: list[str], configured: list[str]):
    found = add_device(hass, "z2m")
    underlyings = [found["climate"] if u == "first" else u for u in underlyings]
    configured = [found["climate"] if u == "first" else u for u in configured]
    add_vtherm_entry(hass, underlying_entity_ids=underlyings)
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Salon",
        unique_id=VTHERM_ENTRY_ID,
        data={
            "target_vtherm_unique_id": VTHERM_ENTRY_ID,
            "quirks": {u: zbt(found) for u in configured},
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return found, entry


async def walk_options(hass: HomeAssistant, entry, found: dict, choices: dict[str, str]):
    """Open the options flow and answer the quirk step of each underlying."""
    result = await hass.config_entries.options.async_init(entry.entry_id)
    while result["type"] is FlowResultType.FORM:
        if result["step_id"] == "quirk":
            choice = choices[result["description_placeholders"]["underlying"]]
            result = await hass.config_entries.options.async_configure(result["flow_id"], {"quirk": choice})
        elif result["step_id"] == "entities":
            result = await hass.config_entries.options.async_configure(
                result["flow_id"], {role: found[role] for role in ROLES}
            )
        else:
            result = await hass.config_entries.options.async_configure(result["flow_id"], {})
    return result


async def test_options_flow_none_deletes_only_that_underlying(hass: HomeAssistant) -> None:
    found, entry = await options_entry(hass, ["first", SECOND], ["first", SECOND])
    result = await walk_options(hass, entry, found, {found["climate"]: "sonoff_trv_zbt", SECOND: "none"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert list(entry.data["quirks"]) == [found["climate"]]


async def test_options_flow_removes_an_underlying_that_left_the_thermostat(hass: HomeAssistant) -> None:
    found, entry = await options_entry(hass, ["first"], ["first", "climate.gone"])
    result = await walk_options(hass, entry, found, {found["climate"]: "sonoff_trv_zbt"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert list(entry.data["quirks"]) == [found["climate"]]


async def test_options_flow_keeps_a_ui_write_to_an_untouched_underlying(hass: HomeAssistant) -> None:
    """The flow was opened before a write of the dashboard to another underlying."""
    from custom_components.vtherm_quirks.quirk_config import async_create_quirk

    found, entry = await options_entry(hass, ["first", SECOND], ["first"])
    await add_service_entry(hass, setup=True)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    # Underlying 1: keep. Underlying 2: none (the snapshot has no quirk there).
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"quirk": "sonoff_trv_zbt"})
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {role: found[role] for role in ROLES}
    )
    result = await hass.config_entries.options.async_configure(result["flow_id"], {})
    assert result["step_id"] == "quirk"
    # The dashboard writes the second underlying while the flow is open.
    await async_create_quirk(hass, VTHERM_ENTRY_ID, SECOND, zbt(found, delta=3.0))
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"quirk": "none"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert set(entry.data["quirks"]) == {found["climate"], SECOND}
    assert entry.data["quirks"][SECOND]["options"]["delta"] == 3.0


async def test_options_flow_aborts_when_the_entry_was_removed(hass: HomeAssistant) -> None:
    found, entry = await options_entry(hass, ["first"], ["first"])
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"quirk": "sonoff_trv_zbt"})
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {role: found[role] for role in ROLES}
    )
    await hass.config_entries.async_remove(entry.entry_id)
    try:
        result = await hass.config_entries.options.async_configure(result["flow_id"], {})
    except Exception as err:  # noqa: BLE001 - Home Assistant may refuse the flow of a removed entry
        assert type(err).__name__ in ("UnknownFlow", "UnknownEntry")
    else:
        assert result["type"] is FlowResultType.ABORT
        assert result["reason"] == "entry_removed"
    assert not hass.config_entries.async_entries(DOMAIN)


async def test_options_flow_with_an_unchanged_quirk_writes_nothing(hass: HomeAssistant) -> None:
    found, entry = await options_entry(hass, ["first"], ["first"])
    before = dict(entry.data)
    with patch.object(hass.config_entries, "async_update_entry") as update:
        result = await walk_options(hass, entry, found, {found["climate"]: "sonoff_trv_zbt"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    # Home Assistant itself resets the options at the end of the flow; the quirks are not written.
    assert all("data" not in call.kwargs for call in update.call_args_list)
    assert dict(entry.data) == before