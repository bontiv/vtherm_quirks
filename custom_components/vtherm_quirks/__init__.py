"""Versatile Thermostat Quirks.

A collection of per-device behavior fixes ("quirks") plugged into Versatile
Thermostat through the underlying hooks of ``vtherm_api``.
"""

from __future__ import annotations

import asyncio
import logging

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.start import async_at_started
from homeassistant.helpers.typing import ConfigType

from .const import (
    CONF_SERVICE,
    CONF_TARGET_VTHERM_UNIQUE_ID,
    DASHBOARD_DOMAIN,
    DASHBOARD_VERSION,
    DATA_FACTORY,
    DATA_QUIRKS,
    DATA_STATIC,
    DATA_UI_PLUGIN,
    DOMAIN,
    FACTORY_NAME,
    MANIFEST_VERSION,
    STATIC_URL,
    UI_MODULE_NAME,
    UI_PLUGIN_ID,
    VTHERM_DOMAIN,
    WWW_DIR,
)
from .manager import find_vtherm_entity
from .quirk_config import quirk_entries
from .repairs import async_sync_service_issue
from .websocket import async_register_commands

_LOGGER = logging.getLogger(__name__)

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

# Names the core needs from vtherm_api to call the hooks (vtherm_api >= 0.13.1).
_REQUIRED_API_NAMES = (
    "InterfaceUnderlyingHvacModeHook",
    "InterfaceValveCommandHook",
    "InterfaceUnderlyingPowerHook",
    "ValveCommand",
    "ValveCommandCause",
    "UNDERLYING_HOOK_TIMEOUT_SEC",
    "InterfaceValveWriteHook",
    "ValveWriteDecision",
    "InterfaceCalibrationOffsetModifier",
)

# Maximum time to wait for a VTherm to finish its startup before giving up on
# the reload check, and the polling interval used while waiting.
_STARTUP_WAIT_TIMEOUT_SEC = 60
_STARTUP_POLL_INTERVAL_SEC = 0.5


def hooks_available() -> bool:
    """True when the installed vtherm_api exposes the underlying hooks contract."""
    try:
        import vtherm_api  # noqa: PLC0415
    except ImportError:
        return False
    return all(hasattr(vtherm_api, name) for name in _REQUIRED_API_NAMES)


async def _async_reload_vtherm(hass: HomeAssistant, unique_id: str) -> None:
    """Reload a VTherm so that it rebuilds its managers (the unique id is its entry id)."""
    vtherm_entry = hass.config_entries.async_get_entry(unique_id)
    if vtherm_entry is None or vtherm_entry.domain != VTHERM_DOMAIN or vtherm_entry.state is not ConfigEntryState.LOADED:
        _LOGGER.debug(
            "VTherm reload skipped for %s: entry found=%s, domain=%s (expected %s), state=%s (expected %s)",
            unique_id,
            vtherm_entry is not None,
            vtherm_entry.domain if vtherm_entry is not None else None,
            VTHERM_DOMAIN,
            vtherm_entry.state if vtherm_entry is not None else None,
            ConfigEntryState.LOADED,
        )
        return
    _LOGGER.debug("Reloading VTherm %s", vtherm_entry.title)
    await hass.config_entries.async_reload(vtherm_entry.entry_id)


async def _async_wait_vtherm_started(hass: HomeAssistant, unique_id: str):
    """Wait until the VTherm finished its startup and return its (re-read) entity.

    Return None when the entity is not found, the VTherm entry is no longer
    loaded, Home Assistant is stopping or the wait timed out. A cancellation
    is propagated.
    """
    loop = asyncio.get_running_loop()
    deadline = loop.time() + _STARTUP_WAIT_TIMEOUT_SEC
    _LOGGER.debug("VTherm %s: waiting for its startup to complete", unique_id)
    while True:
        entity = find_vtherm_entity(hass, unique_id)
        if entity is None:
            _LOGGER.debug(
                "VTherm %s: climate entity not found while waiting for startup",
                unique_id,
            )
            return None
        vtherm_entry = hass.config_entries.async_get_entry(unique_id)
        if vtherm_entry is None or vtherm_entry.state is not ConfigEntryState.LOADED:
            _LOGGER.debug(
                "VTherm %s: entry not loaded anymore while waiting for startup",
                unique_id,
            )
            return None
        if getattr(entity, "is_ready", False):
            _LOGGER.debug("VTherm %s: startup completed", unique_id)
            return entity
        if hass.is_stopping:
            _LOGGER.debug(
                "VTherm %s: Home Assistant is stopping, startup wait aborted",
                unique_id,
            )
            return None
        if loop.time() >= deadline:
            _LOGGER.debug(
                "VTherm %s: startup wait timed out after %ss, no reload",
                unique_id,
                _STARTUP_WAIT_TIMEOUT_SEC,
            )
            return None
        await asyncio.sleep(_STARTUP_POLL_INTERVAL_SEC)


@callback
def _schedule_vtherm_reload(hass: HomeAssistant, unique_id: str, *, only_if_missing: bool = False) -> None:
    """Reload the VTherm in the background, only the concerned one."""

    async def _reload() -> None:
        if only_if_missing:
            entity = await _async_wait_vtherm_started(hass, unique_id)
            if entity is None:
                _LOGGER.debug(
                    "VTherm %s: not started (or not found), reload skipped (only_if_missing)",
                    unique_id,
                )
                return
            if entity.get_feature_manager(FACTORY_NAME) is not None:
                _LOGGER.debug(
                    "VTherm %s: manager %s present after startup, reload skipped (only_if_missing)",
                    unique_id,
                    FACTORY_NAME,
                )
                return
            _LOGGER.debug("VTherm %s: manager %s missing, reloading it", unique_id, FACTORY_NAME)
        else:
            _LOGGER.debug("VTherm %s: reload requested", unique_id)
        await _async_reload_vtherm(hass, unique_id)

    hass.async_create_task(_reload(), f"vtherm_quirks reload {unique_id}")


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Ask for the service entry when an installation has quirk entries and no service."""
    async_sync_service_issue(hass)
    return True


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """The service entry may have been removed, or the last quirk entry."""
    async_sync_service_issue(hass)


async def _async_register_ui_plugin(hass: HomeAssistant) -> None:
    """Serve the built module and declare the UI plugin, when the dashboard and the module exist.

    Nothing is registered, and nothing is logged above debug level, without
    vtherm_dashboard or without the built module (a checkout that was not built).
    """
    if DASHBOARD_DOMAIN not in hass.config.components:
        _LOGGER.debug("vtherm_dashboard is not loaded: no UI plugin")
        return
    module = WWW_DIR / UI_MODULE_NAME
    if not await hass.async_add_executor_job(module.is_file):
        _LOGGER.debug("UI module %s not built: no UI plugin", module)
        return
    http = getattr(hass, "http", None)
    if http is None:
        _LOGGER.debug("The http component is not loaded: no UI plugin")
        return

    from homeassistant.components.http import StaticPathConfig  # noqa: PLC0415
    from vtherm_api import VThermAPI  # noqa: PLC0415

    api = VThermAPI.get_vtherm_api(hass)
    if api is None:
        _LOGGER.debug("VThermAPI not found: no UI plugin")
        return
    data = hass.data.setdefault(DOMAIN, {})
    if not data.get(DATA_STATIC):
        # The URL carries the version, so the files are not cached. Home Assistant cannot unregister a static path.
        await http.async_register_static_paths([StaticPathConfig(STATIC_URL, str(WWW_DIR), cache_headers=False)])
        data[DATA_STATIC] = True
    if data.get(DATA_UI_PLUGIN):
        api.unregister_ui_plugin(UI_PLUGIN_ID)
    api.register_ui_plugin(
        UI_PLUGIN_ID,
        f"{STATIC_URL}/{UI_MODULE_NAME}?v={MANIFEST_VERSION}",
        DASHBOARD_VERSION,
        requires=["core"],
        load_after=["core_tpi"],
    )
    data[DATA_UI_PLUGIN] = True
    _LOGGER.debug("UI plugin %s declared", UI_PLUGIN_ID)


def _async_withdraw_ui_plugin(hass: HomeAssistant) -> None:
    """Withdraw the declaration of the UI plugin (the service entry is unloaded)."""
    data = hass.data.get(DOMAIN, {})
    if not data.pop(DATA_UI_PLUGIN, False):
        return
    from vtherm_api import VThermAPI  # noqa: PLC0415

    api = VThermAPI.get_vtherm_api(hass)
    if api is not None:
        api.unregister_ui_plugin(UI_PLUGIN_ID)
    _LOGGER.debug("UI plugin %s withdrawn", UI_PLUGIN_ID)


async def _async_setup_service(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """The service entry: the websocket commands and the UI plugin exist while it is loaded."""
    async_register_commands(hass)
    await _async_register_ui_plugin(hass)
    entry.async_on_unload(entry.add_update_listener(_async_service_updated))
    async_sync_service_issue(hass)


async def _async_service_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    async_sync_service_issue(hass)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Register the factory and make the targeted VTherm pick up its manager."""
    if entry.data.get(CONF_SERVICE):
        await _async_setup_service(hass, entry)
        return True
    _LOGGER.debug(
        "Setting up entry '%s' (%s), target VTherm %s",
        entry.title,
        entry.entry_id,
        entry.data.get(CONF_TARGET_VTHERM_UNIQUE_ID),
    )
    available = hooks_available()
    _LOGGER.debug("hooks_available=%s", available)
    if not available:
        ir.async_create_issue(
            hass,
            DOMAIN,
            "hooks_unavailable",
            is_fixable=False,
            severity=ir.IssueSeverity.ERROR,
            translation_key="hooks_unavailable",
        )
        _LOGGER.error("vtherm_api does not expose the underlying hooks (0.13.1 or later is required)")
        return False
    ir.async_delete_issue(hass, DOMAIN, "hooks_unavailable")

    from vtherm_api import VThermAPI  # noqa: PLC0415

    from .factory import QuirksManagerFactory  # noqa: PLC0415
    from .repairs import async_check_entry  # noqa: PLC0415

    api = VThermAPI.get_vtherm_api(hass)
    if api is None:
        _LOGGER.debug("VThermAPI not found, setup of '%s' aborted", entry.title)
        return False

    domain_data = hass.data.setdefault(DOMAIN, {})
    if DATA_FACTORY not in domain_data:
        factory = QuirksManagerFactory()
        if api.get_feature_manager(factory.name) is None:
            api.register_feature_manager(factory)
            _LOGGER.debug("Factory %s created and registered in the API", factory.name)
        else:
            _LOGGER.debug(
                "Factory %s created but already registered in the API, not registered again",
                factory.name,
            )
        domain_data[DATA_FACTORY] = factory
    else:
        _LOGGER.debug("Factory %s reused", FACTORY_NAME)

    async_check_entry(hass, entry)
    entry.async_on_unload(entry.add_update_listener(_async_entry_updated))
    async_sync_service_issue(hass)

    target = entry.data[CONF_TARGET_VTHERM_UNIQUE_ID]
    if hass.is_running:
        _LOGGER.debug(
            "Home Assistant is running: scheduling the reload of VTherm %s if its manager is missing",
            target,
        )
        _schedule_vtherm_reload(hass, target, only_if_missing=True)
    else:
        _LOGGER.debug(
            "Home Assistant is not running: the reload of VTherm %s is deferred to the started event",
            target,
        )

        # The VTherm picks the manager up by itself when it starts. If it
        # started before this entry, reload it once Home Assistant is up.
        @callback
        def _on_started(_hass: HomeAssistant) -> None:
            _LOGGER.debug("Home Assistant started: checking the manager of VTherm %s", target)
            _schedule_vtherm_reload(hass, target, only_if_missing=True)

        # The cancel function of async_at_started is safe to call after the
        # callback ran, unlike the one of async_listen_once.
        entry.async_on_unload(async_at_started(hass, _on_started))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unregister the factory with the last entry and release the VTherm."""
    if entry.data.get(CONF_SERVICE):
        # The commands answer service_unavailable from now on, and the UI plugin is no longer declared.
        _async_withdraw_ui_plugin(hass)
        async_sync_service_issue(hass)
        return True
    from vtherm_api import VThermAPI  # noqa: PLC0415

    from .repairs import async_clear_issues, entry_scope  # noqa: PLC0415

    _LOGGER.debug("Unloading entry '%s' (%s)", entry.title, entry.entry_id)
    async_clear_issues(hass, entry_scope(entry))

    others_loaded = any(other.entry_id != entry.entry_id and other.state is ConfigEntryState.LOADED for other in quirk_entries(hass))
    if not others_loaded:
        api = VThermAPI.get_vtherm_api(hass)
        if api is not None:
            api.unregister_feature_manager(FACTORY_NAME)
        hass.data.get(DOMAIN, {}).pop(DATA_FACTORY, None)
        hass.data.get(DOMAIN, {}).pop(DATA_QUIRKS, None)
        _LOGGER.debug("No other entry loaded: factory %s unregistered", FACTORY_NAME)
    else:
        _LOGGER.debug("Other entries still loaded: factory %s kept", FACTORY_NAME)

    if not hass.is_stopping:
        _schedule_vtherm_reload(hass, entry.data[CONF_TARGET_VTHERM_UNIQUE_ID])
    else:
        _LOGGER.debug("Home Assistant is stopping: no reload of the VTherm")
    return True


async def _async_entry_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """The quirks of an entry changed: reload only the VTherm it targets."""
    from .repairs import async_check_entry  # noqa: PLC0415

    _LOGGER.debug("Entry '%s' updated, reloading its VTherm", entry.title)
    async_check_entry(hass, entry)
    _schedule_vtherm_reload(hass, entry.data[CONF_TARGET_VTHERM_UNIQUE_ID])
