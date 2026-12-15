"""Websocket commands to read and change the quirks of a thermostat.

Administrators only. The commands are registered once, by the setup of the
service entry. Home Assistant cannot unregister a command, so each handler
answers ``service_unavailable`` while the service entry is not loaded.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from string import Formatter
from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant
from homeassistant.helpers.translation import async_get_translations

from .const import CONF_ENTITIES, CONF_OPTIONS, CONF_QUIRK, CONF_QUIRKS, DATA_COMMANDS, DOMAIN, FACTORY_NAME
from .descriptors import LANGUAGE_PATTERN, async_describe
from .manager import find_vtherm_entity
from .quirk_config import (
    QuirkConfigError,
    WriteResult,
    async_create_quirk,
    async_delete_quirk,
    async_update_quirk,
    find_quirk_entry,
    get_candidates,
    get_thermostat,
    get_vtherm_entry,
    list_thermostats,
    service_loaded,
    vtherm_infos,
)
from .quirks import compatible_quirks, get_quirk
from .repairs import ReportedIssue, entry_issues

_LOGGER = logging.getLogger(__name__)

_ID = vol.All(str, vol.Length(min=1, max=255))
_LANGUAGE = vol.All(str, vol.Length(max=35), vol.Match(LANGUAGE_PATTERN))
_ENTITIES = {vol.All(str, vol.Length(min=1, max=64)): vol.Any(None, vol.All(str, vol.Length(max=255)))}
_OPTIONS = {vol.All(str, vol.Length(min=1, max=64)): vol.Any(bool, int, float, vol.All(str, vol.Length(max=255)))}

Handler = Callable[[HomeAssistant, websocket_api.ActiveConnection, dict[str, Any]], Awaitable[dict[str, Any]]]


def _command(name: str, fields: dict[Any, Any], handler: Handler):
    """Build an administrator-only command that answers the result of ``handler``."""

    @websocket_api.require_admin
    @websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/{name}", **fields})
    @websocket_api.async_response
    async def command(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
        if not service_loaded(hass):
            connection.send_error(msg["id"], "service_unavailable", "The Dashboard integration service is not loaded")
            return
        try:
            result = await handler(hass, connection, msg)
        except QuirkConfigError as err:
            connection.send_error(msg["id"], err.code, err.code)
            return
        connection.send_result(msg["id"], result)

    command.__name__ = f"ws_{name}"
    return command


def _write_payload(hass: HomeAssistant, vtherm_id: str, result: WriteResult) -> dict[str, Any]:
    payload: dict[str, Any] = {"saved": result.saved, "changed": result.changed, "reload_scheduled": result.saved and result.changed}
    if result.errors:
        payload["errors"] = result.errors
    payload["thermostat"] = get_thermostat(hass, vtherm_id)
    return payload


# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------
async def _list(hass, connection, msg):
    return {"thermostats": list_thermostats(hass)}


async def _thermostat(hass, connection, msg):
    return get_thermostat(hass, msg["vtherm_id"])


async def _candidates(hass, connection, msg):
    return get_candidates(hass, msg["vtherm_id"])


async def _describe(hass, connection, msg):
    quirk_id, vtherm_id = msg.get("quirk"), msg.get("vtherm_id")
    if (quirk_id is None) == (vtherm_id is None):
        raise QuirkConfigError("invalid_format")
    if quirk_id is not None:
        quirk = get_quirk(quirk_id)
        if quirk is None:
            raise QuirkConfigError("quirk_not_compatible")
        quirks = [quirk]
    else:
        quirks = compatible_quirks(vtherm_infos(get_vtherm_entry(hass, vtherm_id)))
    return {"quirks": await async_describe(hass, quirks, msg.get("language"))}


class _Placeholders(dict):
    def __missing__(self, key: str) -> str:
        return "{" + key + "}"


def _render_alert(issue: ReportedIssue, texts: dict[str, str]) -> dict[str, Any]:
    base = f"component.{DOMAIN}.issues.{issue.translation_key}"
    placeholders = _Placeholders({key: str(value) for key, value in issue.placeholders.items()})
    return {
        "id": issue.issue_id,
        "key": issue.translation_key,
        "severity": str(issue.severity),
        "underlying": issue.placeholders.get("underlying"),
        "title": Formatter().vformat(texts.get(f"{base}.title", issue.translation_key), (), placeholders),
        "description": Formatter().vformat(texts.get(f"{base}.description", ""), (), placeholders),
    }


async def _status(hass, connection, msg):
    vtherm_id = msg["vtherm_id"]
    get_vtherm_entry(hass, vtherm_id)
    entry = find_quirk_entry(hass, vtherm_id)
    stored = (entry.data.get(CONF_QUIRKS) if entry is not None else None) or {}
    entity = find_vtherm_entity(hass, vtherm_id)
    manager = entity.get_feature_manager(FACTORY_NAME) if entity is not None and hasattr(entity, "get_feature_manager") else None
    if manager is not None:
        states = {underlying: manager.state_of(underlying) for underlying in stored}
        issues = manager.current_issues()
    else:
        states = {underlying: "not_started" for underlying in stored}
        issues = entry_issues(hass, entry) if entry is not None else []
    language = msg.get("language") or hass.config.language
    texts: dict[str, str] = {}
    for lang in dict.fromkeys(["en", language]):
        texts.update(await async_get_translations(hass, lang, "issues", [DOMAIN]))
    return {
        "vtherm_id": vtherm_id,
        "started": manager is not None,
        "quirks": [{"underlying": underlying, "state": state} for underlying, state in states.items()],
        "alerts": [_render_alert(issue, texts) for issue in issues],
    }


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------
async def _create(hass, connection, msg):
    conf = {CONF_QUIRK: msg["quirk"], CONF_ENTITIES: msg.get(CONF_ENTITIES), CONF_OPTIONS: msg.get(CONF_OPTIONS)}
    result = await async_create_quirk(hass, msg["vtherm_id"], msg["underlying"], conf, msg.get("revision"))
    return _write_payload(hass, msg["vtherm_id"], result)


async def _update(hass, connection, msg):
    conf = {CONF_ENTITIES: msg.get(CONF_ENTITIES), CONF_OPTIONS: msg.get(CONF_OPTIONS)}
    result = await async_update_quirk(hass, msg["vtherm_id"], msg["underlying"], conf, msg["revision"])
    return _write_payload(hass, msg["vtherm_id"], result)


async def _delete(hass, connection, msg):
    result = await async_delete_quirk(hass, msg["vtherm_id"], msg["underlying"], msg["revision"])
    return _write_payload(hass, msg["vtherm_id"], result)


_LANG = {vol.Optional("language"): _LANGUAGE}
_WRITE = {vol.Required("vtherm_id"): _ID, vol.Required("underlying"): _ID}
_FIELDS = {vol.Optional(CONF_ENTITIES): _ENTITIES, vol.Optional(CONF_OPTIONS): _OPTIONS}

COMMANDS = (
    _command("list", {}, _list),
    _command("thermostat", {vol.Required("vtherm_id"): _ID, **_LANG}, _thermostat),
    _command("candidates", {vol.Required("vtherm_id"): _ID, **_LANG}, _candidates),
    _command("describe", {vol.Optional("quirk"): _ID, vol.Optional("vtherm_id"): _ID, **_LANG}, _describe),
    _command("status", {vol.Required("vtherm_id"): _ID, **_LANG}, _status),
    _command("create", {**_WRITE, vol.Required("quirk"): _ID, vol.Optional("revision"): _ID, **_FIELDS}, _create),
    _command("update", {**_WRITE, vol.Required("revision"): _ID, **_FIELDS}, _update),
    _command("delete", {**_WRITE, vol.Required("revision"): _ID}, _delete),
)


def async_register_commands(hass: HomeAssistant) -> None:
    """Register the commands once per process."""
    data = hass.data.setdefault(DOMAIN, {})
    if data.get(DATA_COMMANDS):
        return
    for command in COMMANDS:
        websocket_api.async_register_command(hass, command)
    data[DATA_COMMANDS] = True
    _LOGGER.debug("Websocket commands registered")
