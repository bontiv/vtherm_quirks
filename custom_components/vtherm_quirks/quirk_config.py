"""Services shared by the config flow and the websocket commands.

One validation and one write path for the quirks of a thermostat. Nothing here
depends on a flow or on a websocket type, and nothing imports ``__init__``.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import SOURCE_IMPORT, ConfigEntry, ConfigEntryState, UnknownEntry
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import config_validation as cv

from .const import (
    CONF_ENTITIES,
    CONF_OPTIONS,
    CONF_QUIRK,
    CONF_QUIRKS,
    CONF_SERVICE,
    CONF_TARGET_VTHERM_UNIQUE_ID,
    DATA_LOCKS,
    DOMAIN,
    VT_CONF_NAME,
    VT_CONF_THERMOSTAT_TYPE,
    VT_CONF_UNDERLYING_LIST,
    VT_THERMOSTAT_CENTRAL_CONFIG,
    VTHERM_DOMAIN,
)
from .quirks import BaseQuirk, compatible_quirks, detect_quirk, get_quirk
from .quirks.base import get_device_of_entity

_LOGGER = logging.getLogger(__name__)

_FAILED_STATES = (
    ConfigEntryState.SETUP_ERROR,
    ConfigEntryState.SETUP_RETRY,
    ConfigEntryState.MIGRATION_ERROR,
    ConfigEntryState.FAILED_UNLOAD,
)


class QuirkConfigError(Exception):
    """A request refused with a code (the error code of the websocket commands)."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(slots=True)
class WriteResult:
    """Result of a write. ``saved`` is False when the validation refused it."""

    saved: bool
    changed: bool = False
    errors: dict[str, str] = field(default_factory=dict)
    entry_id: str | None = None


# ---------------------------------------------------------------------------
# Entries of the domain, split by kind
# ---------------------------------------------------------------------------
def service_entry(hass: HomeAssistant) -> ConfigEntry | None:
    """The service entry, whatever its state."""
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.data.get(CONF_SERVICE):
            return entry
    return None


def quirk_entries(hass: HomeAssistant) -> list[ConfigEntry]:
    """The entries that target a thermostat (the service entry is never one)."""
    return [entry for entry in hass.config_entries.async_entries(DOMAIN) if not entry.data.get(CONF_SERVICE) and CONF_TARGET_VTHERM_UNIQUE_ID in entry.data]


def service_usable(hass: HomeAssistant) -> bool:
    """True when the service entry exists, is enabled and is not failed.

    A service entry that is not loaded yet, loading or unloading counts as
    usable: those states are normal during a start or a reload.
    """
    entry = service_entry(hass)
    return entry is not None and entry.disabled_by is None and entry.state not in _FAILED_STATES


def service_loaded(hass: HomeAssistant) -> bool:
    """True when the service entry is set up (the commands answer)."""
    entry = service_entry(hass)
    return entry is not None and entry.state is ConfigEntryState.LOADED


def find_quirk_entry(hass: HomeAssistant, vtherm_id: str) -> ConfigEntry | None:
    """The quirk entry of a thermostat, whatever its state."""
    for entry in quirk_entries(hass):
        if entry.data.get(CONF_TARGET_VTHERM_UNIQUE_ID) == vtherm_id:
            return entry
    return None


def get_vtherm_entry(hass: HomeAssistant, vtherm_id: str) -> ConfigEntry:
    """The entry of a Versatile Thermostat, not its central configuration."""
    entry = hass.config_entries.async_get_entry(vtherm_id)
    if entry is None or entry.domain != VTHERM_DOMAIN or vtherm_infos(entry).get(VT_CONF_THERMOSTAT_TYPE) == VT_THERMOSTAT_CENTRAL_CONFIG:
        raise QuirkConfigError("thermostat_not_found")
    return entry


def vtherm_infos(entry: ConfigEntry) -> dict[str, Any]:
    """Merged configuration of a VTherm entry."""
    return {**entry.data, **entry.options}


def vtherm_name(entry: ConfigEntry) -> str:
    """Name of a VTherm."""
    return vtherm_infos(entry).get(VT_CONF_NAME) or entry.title


# ---------------------------------------------------------------------------
# Resolved configuration and revision
# ---------------------------------------------------------------------------
def _canon(value: Any) -> Any:
    """Plain JSON value where ``1`` and ``1.0`` are the same."""
    if isinstance(value, bool):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, Mapping):
        return {str(key): _canon(val) for key, val in sorted(value.items(), key=lambda item: str(item[0]))}
    if isinstance(value, (list, tuple)):
        return [_canon(val) for val in value]
    return value


def resolve_conf(conf: Mapping[str, Any]) -> dict[str, Any]:
    """A stored quirk with the options resolved (defaults filled), for comparisons."""
    quirk = get_quirk(conf.get(CONF_QUIRK))
    options = dict(conf.get(CONF_OPTIONS) or {})
    if quirk is not None:
        try:
            options = quirk.resolve_options(options)
        except vol.Invalid:
            # The manager falls back to the defaults for invalid stored options.
            options = quirk.resolve_options({})
    entities = {key: val for key, val in (conf.get(CONF_ENTITIES) or {}).items() if val}
    return _canon({CONF_QUIRK: conf.get(CONF_QUIRK), CONF_ENTITIES: entities, CONF_OPTIONS: options})


def quirks_revision(quirks: Mapping[str, Mapping[str, Any]] | None) -> str:
    """Revision token of a map of quirks, computed on the resolved configuration."""
    resolved = {underlying: resolve_conf(conf) for underlying, conf in (quirks or {}).items()}
    return hashlib.sha256(json.dumps(resolved, sort_keys=True).encode()).hexdigest()[:16]


def entry_revision(entry: ConfigEntry | None) -> str:
    """Revision token of a quirk entry (the revision of the empty map when None)."""
    return quirks_revision(entry.data.get(CONF_QUIRKS) if entry is not None else None)


def _check_revision(entry: ConfigEntry | None, revision: str | None) -> None:
    if revision is not None and revision != entry_revision(entry):
        raise QuirkConfigError("stale_revision")


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------
def validate_quirk_conf(
    hass: HomeAssistant,
    vtherm_entry: ConfigEntry,
    underlying: str,
    conf: Mapping[str, Any],
) -> tuple[dict[str, Any], dict[str, str]]:
    """Validate a quirk configuration of an underlying.

    Return the clean configuration and the field errors (option key or
    ``entities.<role>`` to a code). Raise ``QuirkConfigError`` for what is not
    a field: ``underlying_not_found`` and ``quirk_not_compatible``.
    """
    infos = vtherm_infos(vtherm_entry)
    if underlying not in (infos.get(VT_CONF_UNDERLYING_LIST) or []):
        raise QuirkConfigError("underlying_not_found")
    quirk = get_quirk(conf.get(CONF_QUIRK))
    if quirk is None or quirk not in compatible_quirks(infos):
        raise QuirkConfigError("quirk_not_compatible")

    errors: dict[str, str] = {}
    roles = {role.key: role for role in quirk.entity_roles()}
    entities: dict[str, str] = {}
    for key, value in (conf.get(CONF_ENTITIES) or {}).items():
        role = roles.get(key)
        if role is None:
            errors[f"entities.{key}"] = "unknown_role"
        elif value:
            try:
                entity_id = cv.entity_id(value)
            except vol.Invalid:
                errors[f"entities.{key}"] = "invalid_entity"
                continue
            if entity_id.split(".", 1)[0] not in role.domains:
                errors[f"entities.{key}"] = "invalid_domain"
            else:
                entities[key] = entity_id
    for key, role in roles.items():
        if role.required and not entities.get(key) and f"entities.{key}" not in errors:
            errors[f"entities.{key}"] = "required"

    options: dict[str, Any] = {}
    try:
        options = quirk.resolve_options(conf.get(CONF_OPTIONS))
    except vol.Invalid as err:
        for sub in getattr(err, "errors", None) or [err]:
            key = str(sub.path[0]) if sub.path else "options"
            errors[key] = "unknown_option" if type(sub).__name__ == "ExtraKeysInvalid" else "invalid"
    if errors:
        return {}, errors
    return {CONF_QUIRK: quirk.quirk_id, CONF_ENTITIES: entities, CONF_OPTIONS: options}, {}


def validate_thermostat_data(hass: HomeAssistant, data: Mapping[str, Any]) -> tuple[ConfigEntry, dict[str, dict[str, Any]]]:
    """Validate the data of an import (a thermostat and its quirks).

    Raise ``QuirkConfigError`` (``invalid_import`` when a field is refused).
    """
    vtherm_entry = get_vtherm_entry(hass, str(data.get(CONF_TARGET_VTHERM_UNIQUE_ID)))
    quirks = data.get(CONF_QUIRKS)
    if not isinstance(quirks, Mapping) or not quirks:
        raise QuirkConfigError("invalid_import")
    clean: dict[str, dict[str, Any]] = {}
    for underlying, conf in quirks.items():
        conf_clean, errors = validate_quirk_conf(hass, vtherm_entry, underlying, conf)
        if errors:
            raise QuirkConfigError("invalid_import")
        clean[underlying] = conf_clean
    return vtherm_entry, clean


# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------
def _quirk_payload(conf: Mapping[str, Any]) -> dict[str, Any]:
    quirk = get_quirk(conf.get(CONF_QUIRK))
    resolved = resolve_conf(conf)
    return {
        "quirk": conf.get(CONF_QUIRK),
        "title": quirk.title if quirk is not None else str(conf.get(CONF_QUIRK)),
        "entities": resolved[CONF_ENTITIES],
        "options": resolved[CONF_OPTIONS],
    }


def list_thermostats(hass: HomeAssistant) -> list[dict[str, Any]]:
    """One line per quirk entry, never the service entry."""
    lines = []
    for entry in quirk_entries(hass):
        target = entry.data[CONF_TARGET_VTHERM_UNIQUE_ID]
        vtherm = hass.config_entries.async_get_entry(target)
        lines.append(
            {
                "vtherm_id": target,
                "name": vtherm_name(vtherm) if vtherm is not None else entry.title,
                "entry_id": entry.entry_id,
                "count": len(entry.data.get(CONF_QUIRKS) or {}),
            }
        )
    return lines


def get_thermostat(hass: HomeAssistant, vtherm_id: str) -> dict[str, Any]:
    """The quirks of a thermostat, and the underlyings with none."""
    vtherm = get_vtherm_entry(hass, vtherm_id)
    infos = vtherm_infos(vtherm)
    entry = find_quirk_entry(hass, vtherm_id)
    stored = (entry.data.get(CONF_QUIRKS) if entry is not None else None) or {}
    return {
        "vtherm_id": vtherm_id,
        "name": vtherm_name(vtherm),
        "type": infos.get(VT_CONF_THERMOSTAT_TYPE),
        "eligible": bool(compatible_quirks(infos)),
        "entry_id": entry.entry_id if entry is not None else None,
        "revision": entry_revision(entry),
        "underlyings": [{"underlying": underlying, "quirk": _quirk_payload(stored[underlying]) if underlying in stored else None} for underlying in infos.get(VT_CONF_UNDERLYING_LIST) or []],
    }


def get_candidates(hass: HomeAssistant, vtherm_id: str) -> dict[str, Any]:
    """Per underlying, the compatible quirks, the detected one and the entities found."""
    vtherm = get_vtherm_entry(hass, vtherm_id)
    infos = vtherm_infos(vtherm)
    compatible = compatible_quirks(infos)
    underlyings: list[dict[str, Any]] = []
    for underlying in (infos.get(VT_CONF_UNDERLYING_LIST) or []) if compatible else []:
        device = get_device_of_entity(hass, underlying)
        detected = detect_quirk(device, infos)
        quirks = []
        for quirk in compatible:
            found = quirk.discover_entities(hass, device) if device is not None else {}
            quirks.append(
                {
                    "quirk": quirk.quirk_id,
                    "title": quirk.title,
                    "detected": detected is quirk,
                    "entities": {role.key: found.get(role.key) for role in quirk.entity_roles()},
                }
            )
        underlyings.append({"underlying": underlying, "detected": detected.quirk_id if detected else None, "quirks": quirks})
    return {"vtherm_id": vtherm_id, "eligible": bool(compatible), "underlyings": underlyings}


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------
def _lock(hass: HomeAssistant, vtherm_id: str) -> asyncio.Lock:
    """One lock per thermostat (also covers its first quirk, which has no entry yet)."""
    locks = hass.data.setdefault(DOMAIN, {}).setdefault(DATA_LOCKS, {})
    return locks.setdefault(vtherm_id, asyncio.Lock())


async def _async_store(hass: HomeAssistant, entry: ConfigEntry, quirks: dict[str, dict[str, Any]]) -> bool:
    """Write the quirks of an entry once. Return False when nothing changes."""
    if quirks_revision(quirks) == entry_revision(entry):
        return False
    try:
        return hass.config_entries.async_update_entry(entry, data={**entry.data, CONF_QUIRKS: quirks})
    except UnknownEntry as err:
        raise QuirkConfigError("entry_removed") from err


async def async_create_quirk(
    hass: HomeAssistant,
    vtherm_id: str,
    underlying: str,
    conf: Mapping[str, Any],
    revision: str | None = None,
) -> WriteResult:
    """Add the quirk of an underlying that has none."""
    async with _lock(hass, vtherm_id):
        vtherm = get_vtherm_entry(hass, vtherm_id)
        if not compatible_quirks(vtherm_infos(vtherm)):
            raise QuirkConfigError("not_eligible")
        entry = find_quirk_entry(hass, vtherm_id)
        _check_revision(entry, revision)
        if entry is not None and underlying in (entry.data.get(CONF_QUIRKS) or {}):
            raise QuirkConfigError("already_configured")
        clean, errors = validate_quirk_conf(hass, vtherm, underlying, conf)
        if errors:
            return WriteResult(False, errors=errors)
        if entry is None:
            result = await hass.config_entries.flow.async_init(
                DOMAIN,
                context={"source": SOURCE_IMPORT},
                data={CONF_TARGET_VTHERM_UNIQUE_ID: vtherm_id, CONF_QUIRKS: {underlying: clean}},
            )
            if result["type"] is FlowResultType.CREATE_ENTRY:
                return WriteResult(True, True, entry_id=result["result"].entry_id)
            if result.get("reason") == "service_missing":
                raise QuirkConfigError("service_unavailable")
            if result.get("reason") != "already_configured":
                raise QuirkConfigError(str(result.get("reason")))
            # An entry was created outside the lock (a user, at the same moment): add to it.
            entry = find_quirk_entry(hass, vtherm_id)
            if entry is None:
                raise QuirkConfigError("entry_removed")
            if underlying in (entry.data.get(CONF_QUIRKS) or {}):
                raise QuirkConfigError("already_configured")
        quirks = {**(entry.data.get(CONF_QUIRKS) or {}), underlying: clean}
        changed = await _async_store(hass, entry, quirks)
        return WriteResult(True, changed, entry_id=entry.entry_id)


async def async_update_quirk(
    hass: HomeAssistant,
    vtherm_id: str,
    underlying: str,
    conf: Mapping[str, Any],
    revision: str | None = None,
) -> WriteResult:
    """Replace the entities and the options of a quirk, keeping its quirk id."""
    async with _lock(hass, vtherm_id):
        vtherm = get_vtherm_entry(hass, vtherm_id)
        entry = find_quirk_entry(hass, vtherm_id)
        stored = (entry.data.get(CONF_QUIRKS) if entry is not None else None) or {}
        if entry is None or underlying not in stored:
            raise QuirkConfigError("quirk_not_configured")
        _check_revision(entry, revision)
        clean, errors = validate_quirk_conf(
            hass,
            vtherm,
            underlying,
            {CONF_QUIRK: stored[underlying].get(CONF_QUIRK), CONF_ENTITIES: conf.get(CONF_ENTITIES), CONF_OPTIONS: conf.get(CONF_OPTIONS)},
        )
        if errors:
            return WriteResult(False, errors=errors)
        changed = await _async_store(hass, entry, {**stored, underlying: clean})
        return WriteResult(True, changed, entry_id=entry.entry_id)


async def async_delete_quirk(hass: HomeAssistant, vtherm_id: str, underlying: str, revision: str | None = None) -> WriteResult:
    """Remove the quirk of an underlying, and the entry with its last quirk."""
    async with _lock(hass, vtherm_id):
        get_vtherm_entry(hass, vtherm_id)
        entry = find_quirk_entry(hass, vtherm_id)
        stored = (entry.data.get(CONF_QUIRKS) if entry is not None else None) or {}
        if entry is None or underlying not in stored:
            raise QuirkConfigError("quirk_not_configured")
        _check_revision(entry, revision)
        remaining = {key: conf for key, conf in stored.items() if key != underlying}
        if not remaining:
            # Only the entry of this thermostat: never the service entry.
            await hass.config_entries.async_remove(entry.entry_id)
            return WriteResult(True, True)
        changed = await _async_store(hass, entry, remaining)
        return WriteResult(True, changed, entry_id=entry.entry_id)


async def async_apply_changes(
    hass: HomeAssistant,
    entry: ConfigEntry,
    vtherm_id: str,
    changes: Mapping[str, Mapping[str, Any] | None],
) -> bool:
    """Apply the underlyings touched by the options flow, in one write.

    ``changes`` maps an underlying to its new quirk, or to None to delete it.
    Raise ``QuirkConfigError``: ``entry_removed`` when the entry is gone,
    ``invalid_import`` when a quirk fails the validation.
    """
    async with _lock(hass, vtherm_id):
        current = hass.config_entries.async_get_entry(entry.entry_id)
        if current is None:
            raise QuirkConfigError("entry_removed")
        vtherm = get_vtherm_entry(hass, vtherm_id)
        quirks = dict(current.data.get(CONF_QUIRKS) or {})
        for underlying, conf in changes.items():
            if conf is None:
                quirks.pop(underlying, None)
                continue
            clean, errors = validate_quirk_conf(hass, vtherm, underlying, conf)
            if errors:
                raise QuirkConfigError("invalid_import")
            quirks[underlying] = clean
        # shortcut: when the UI removed the other quirks meanwhile, this writes an empty map
        # instead of removing the entry; upgrade if that case shows up.
        return await _async_store(hass, current, quirks)
