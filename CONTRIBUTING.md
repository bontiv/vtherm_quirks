# Contributing a quirk

A quirk is a behavior fix for one device model, plugged into Versatile Thermostat (VTherm) through the underlying hooks of `vtherm_api`. Contributions of quirks are welcome as pull requests. This guide explains how the plugin is built and what a quirk must provide.

## How the pieces fit

```text
custom_components/vtherm_quirks/
  __init__.py        # setup / unload: registers the factory, reloads the concerned VTherm
  config_flow.py     # one entry per VTherm: quirk and entities per underlying, quirk options
  factory.py         # QuirksManagerFactory (name "vtherm_quirks")
  manager.py         # QuirksManager: dispatches the hooks to the quirks
  repairs.py         # issues reported by check_configuration
  const.py           # constants shared by the framework and several quirks
  quirks/
    __init__.py      # discovers the quirk modules (QUIRKS) and the helpers
    base.py          # BaseQuirk, EntityRole, QuirkIssue
    _tuya_preset.py  # TuyaPresetQuirk: keeps a Tuya preset in line with the mode of VTherm
    _zigbee_roles.py # RoleSpec: finds the entities of a device under Zigbee2MQTT and ZHA
    eurotronic_trv.py
    moes_brt100.py
    moes_trv601.py
    sonoff_trv_zbt.py
    sonoff_trvzb.py
    tuya_tv02.py
```

Modules starting with `_` hold code shared by several quirks: the registry does not look for quirks in them.

- The **registry** (`quirks/__init__.py`) discovers the quirk classes when the package is imported: it imports every module of `quirks/` except `base` and the ones starting with `_`, and keeps the `BaseQuirk` subclasses defined there that have a `quirk_id`. Adding a quirk means adding a module, there is no list to edit. A module that fails to import is logged and skipped, and a duplicate `quirk_id` is logged and ignored.
- The **`QuirksManager`** is the only feature manager of the plugin, one per VTherm. It implements the three hooks and the optional contracts of the core (see below) and forwards each call to the quirk instance bound to the underlying concerned. It only forwards a call to a quirk whose class defines the method.
- A **quirk instance** exists for each configured underlying. It keeps its own state (tasks, locks) and only implements the hooks it needs.

The plugin never imports the private modules of the VTherm core. The VTherm configuration is read from `runtime.entry_infos`, with the keys declared in `const.py` (prefix `VT_CONF_`).

`const.py` only keeps what the framework and several quirks share: the integration keys, the `VT_CONF_` keys, the scopes, the underlying types and the command causes. Everything specific to a device (manufacturer and model, Zigbee2MQTT and ZHA entity names, option keys, defaults and limits) is a constant of the module of its quirk.

## The hooks

They come from `vtherm_api` (0.13.1 or later). The three hooks are notifications: none of them modifies or cancels the command of the core.

```python
async def async_before_underlying_hvac_mode(
    self, climate_entity_id: str, hvac_mode: str, current_hvac_mode: str | None, command_cause: str | None
) -> None: ...

async def async_after_valve_command(self, command: ValveCommand) -> None: ...

async def async_on_underlying_power(self, command: UnderlyingPowerCommand) -> None: ...
```

Rules every quirk must respect:

- The core awaits the hook, then sends its command. Return fast. The core cuts the call after `UNDERLYING_HOOK_TIMEOUT_SEC` (10 seconds) and sends its command anyway.
- A long treatment (waiting, retries) runs in a background task started with `self.spawn(coro, name)`. The default `async_stop` cancels it.
- Do not queue work: when a request arrives while the task is busy, remember it and run one more round with the latest data at the end (coalescing).
- Anything that must be done before the core command (for example before a device goes OFF) is written inside the hook, with `blocking=True`, because the core goes on when the hook returns.
- Restore what you changed in a `finally` block, so that a cancellation leaves the device in a clean state.
- Do not catch `asyncio.CancelledError`. Other exceptions that escape a hook are logged by the manager with the `quirk_id`.

## The optional contracts

`vtherm_api` 0.10.0 adds two contracts that, unlike the hooks, change what the core does. A quirk defines only the methods it needs, and the manager forwards a call to the quirk of the climate concerned (`climate_entity_id`) only when its class defines the method. Without a quirk or without the method, the manager answers `None`, which leaves the core unchanged. An exception is logged with the `quirk_id` and also gives `None`.

```python
async def async_before_valve_write(self, request: ValveWriteRequest) -> ValveWriteDecision | None: ...

def adjust_calibration_offset(self, request: CalibrationOffsetRequest) -> float | None: ...
```

- `async_before_valve_write` is awaited by the core before it writes the opening degree of a valve regulation underlying. Return `ValveWriteDecision(opening_degree=...)` to change the value, `ValveWriteDecision(handled=True, opening_degree=<final value>, settle_sec=...)` when the quirk writes the valve itself (the core then writes nothing and does not repair the valve for `settle_sec` seconds), or `None` to leave the value. It has the same time limit as the hooks: a long sequence runs in a task started with `spawn`, and `settle_sec` announces its duration. `async_after_valve_command` is still called with the final value, `ValveCommand.written_by_plugin` is true when the quirk wrote the valve. The hook is also called after each forced write of the valve recalibration (full opening, then full closing) with the cause `recalibration`: a quirk that owns a companion entity aligns it there, and one that treats unknown causes like a regulation must ignore it. `async_before_valve_write` is not called for the recalibration.
- `adjust_calibration_offset` is a plain function. It receives the offset computed by the core and returns the one to write, or `None` to keep it.

## The `BaseQuirk` contract

```python
class BaseQuirk:
    quirk_id: ClassVar[str]                      # "sonoff_trv_zbt", stored in the config entry
    title: ClassVar[str]                         # shown in the config flow and the repairs
    underlying_types: ClassVar[frozenset[str]]   # {"climate"}, {"switch"}, {"valve"}
    vtherm_scopes: ClassVar[frozenset[str]]      # {"over_climate_valve"}, {"over_climate"}, {"over_switch"}, {"over_valve"}

    @classmethod
    def match_device(cls, device: DeviceEntry) -> bool: ...
    @classmethod
    def discover_entities(cls, hass, device) -> dict[str, str | None]: ...
    @classmethod
    def entity_roles(cls) -> list[EntityRole]: ...
    @classmethod
    def options_schema(cls) -> vol.Schema: ...

    def __init__(self, hass, runtime, underlying_entity_id, entities, options): ...
    async def async_startup(self) -> None: ...
    def on_underlying_state(self, old_state, new_state) -> None: ...
    def check_configuration(self) -> list[QuirkIssue]: ...

    # Helpers, already implemented
    log                                          # logger, messages prefixed with the underlying
    underlying_state / underlying_available      # state of the underlying
    def spawn(self, coro, name) -> asyncio.Task: ...
    async def call_service(self, domain, service, data, *, blocking=True) -> bool: ...
    async def async_sleep(self, seconds) -> None: ...

# Module functions of quirks/base.py
def to_float(value) -> float | None: ...                                 # None instead of an exception
def clamp_temperature(value, minimum, maximum, digits=1) -> float: ...  # range of the device
```

- `match_device` is true when the device registry entry is the model handled. Match on the manufacturer and the model, under every integration you support (the model string differs between Zigbee2MQTT and ZHA).
- `discover_entities` finds the entities the quirk needs on the device, by role key. Include disabled entities (`include_disabled_entities=True`): some integrations disable them by default. Return `None` for a role that is not found.
- `entity_roles` lists the roles shown in the config flow, with the accepted domains and whether each one is required. A quirk is configured, and receives hooks, only when all its required roles are filled.
- `options_schema` describes the options with defaults, so that `options_schema()({})` is valid. Use selectors, they are rendered by the config flow.
- `async_startup` runs once Home Assistant is running: put the device back in a clean state.
- `on_underlying_state` is called on each state change of the underlying, only when the quirk defines it. It is a callback: start the work that awaits with `spawn`.
- The default `async_start` and `async_stop` handle the subscriptions and the tasks. Override them only for something else to undo, and call `super()`.
- Use the helpers: `call_service` logs a failure and never raises, `async_sleep` is cancellable and follows the clock of the tests (`async_fire_time_changed`), `self.log.debug(...)` adds the underlying to the message. Log the decisions, not every branch: the manager already logs each hook with its arguments.
- `check_configuration` is synchronous and cheap, it runs at every VTherm cycle. It returns the problems to report as `QuirkIssue(key, placeholders=...)`. A problem found at runtime, for example in a state listener, is kept by the quirk and returned by the next `check_configuration`. Call `self.request_issue_sync()` so that the repairs are updated at once, without waiting for the next cycle.

`quirk_id`, `underlying_types` and `vtherm_scopes` decide when the quirk is offered: the VTherm must have an underlying of one of the types and one of the scopes. `over_climate_valve` is an `over_climate` with the direct valve control (`auto_regulation_valve`).

## The service entry and the websocket commands

The first configuration flow creates one singleton entry, **Dashboard integration** (unique id `vtherm_quirks`, data `{"service": true}`). It holds no quirk. The next flows create the quirk entries, one per thermostat, as before. An installation that has quirk entries and no usable service (missing, disabled or failed) gets the repair `dashboard_service_missing`, whose fix creates, enables or reloads the service. The service entry cannot be removed from the dashboard.

While the service entry is loaded, administrators can use these websocket commands (`quirk_config.py` holds the shared validation and writes, `websocket.py` the commands, `descriptors.py` the option descriptors). Every handler answers the error `service_unavailable` while the service is not loaded. Unknown fields are refused. `language` must be a language tag.

| Command | Fields | Answer |
| --- | --- | --- |
| `vtherm_quirks/list` | none | the quirk entries: `vtherm_id`, `name`, `entry_id`, `count` |
| `vtherm_quirks/thermostat` | `vtherm_id` | name, type, `eligible`, `entry_id` or null, `revision`, the quirk of each underlying |
| `vtherm_quirks/candidates` | `vtherm_id` | per underlying, the compatible quirks, the detected one and the entities found |
| `vtherm_quirks/describe` | `quirk` or `vtherm_id`, `language` | descriptors of the entity roles and options, with translated labels |
| `vtherm_quirks/create` | `vtherm_id`, `underlying`, `quirk`, `entities`, `options`, `revision` (optional) | the new thermostat state, `saved`, `changed`, `reload_scheduled` |
| `vtherm_quirks/update` | `vtherm_id`, `underlying`, `revision`, `entities`, `options` | same |
| `vtherm_quirks/delete` | `vtherm_id`, `underlying`, `revision` | same; the last quirk removes the entry of the thermostat |
| `vtherm_quirks/status` | `vtherm_id`, `language` | the state of each quirk and the current alerts |

A refused value is a result with `saved` false and an `errors` map (an option key or `entities.<role>` to a code). Other failures are errors: `unauthorized`, `service_unavailable`, `thermostat_not_found`, `not_eligible`, `quirk_not_compatible`, `underlying_not_found`, `already_configured`, `quirk_not_configured`, `stale_revision`, `entry_removed`. The `revision` is a hash of the resolved configuration; a write that leaves it unchanged reloads nothing.

## UI module

`ui/` holds the UI plugin that vtherm_dashboard loads: TypeScript, Vite, `@vtherm/dashboard-sdk` (0.4 series) and vitest with the fake dashboard of the SDK. A change that only touches Python needs neither Node nor npm.

```bash
cd ui
npm ci            # with the committed lockfile
npm run typecheck
npm test
npm run build     # writes custom_components/vtherm_quirks/www/
```

`custom_components/vtherm_quirks/www/` is ignored by git: the CI and the release build it, and the release archive carries it. A checkout that was not built works as before, with no UI plugin (nothing is registered and nothing is logged above debug level).

The integration declares the plugin (identifier `vtherm_quirks`, module `/vtherm_quirks_static/vtherm-quirks.js`, `dashboard_version` `>=0.4,<1.0`, `requires` `core`, `load_after` `core_tpi`) when the service entry is set up and `vtherm_dashboard` is loaded. If the dashboard is installed after Home Assistant started, reload the integration or restart.

To try the module without installing it: run `npm run dev` (port 5173, with the cross-origin header), then in the development page of the dashboard add an entry for `vtherm_quirks` with the URL `http://localhost:5173/src/main.ts`. If `www/` was never built, the entry is declared there, not replaced, so give `dashboard_version` `>=0.4,<1.0` and `requires` `core`; or build once.

## Minimal example

A quirk that only follows the power requested from a switch and logs it:

```python
"""Quirk example: log the power requested from a switch."""

from __future__ import annotations

from typing import ClassVar

from homeassistant.helpers.device_registry import DeviceEntry
from vtherm_api import UnderlyingPowerCommand

from ..const import SCOPE_OVER_SWITCH, UNDERLYING_SWITCH
from .base import BaseQuirk, EntityRole


class AcmeRelayQuirk(BaseQuirk):
    quirk_id: ClassVar[str] = "acme_relay"
    title: ClassVar[str] = "Acme relay"
    underlying_types: ClassVar[frozenset[str]] = frozenset({UNDERLYING_SWITCH})
    vtherm_scopes: ClassVar[frozenset[str]] = frozenset({SCOPE_OVER_SWITCH})

    @classmethod
    def match_device(cls, device: DeviceEntry) -> bool:
        return (device.manufacturer or "").upper() == "ACME" and device.model == "RELAY-1"

    @classmethod
    def entity_roles(cls) -> list[EntityRole]:
        return [EntityRole("relay", ("switch",))]

    # Only the hook the quirk needs.
    async def async_on_underlying_power(self, command: UnderlyingPowerCommand) -> None:
        self.log.debug("requested %.0f%%", command.requested_on_percent * 100)
```

Save it as `quirks/acme_relay.py`. It is discovered automatically, there is nothing to register. Keep its device identifiers, option keys and limits as constants at the top of this module.

For a quirk with `entity_roles` or `options_schema` of its own, also add:

- the labels of the role keys and of the option keys under `config.step.entities.data`, `config.step.options.data` and the same keys under `options.step` in `translations/en.json`, `fr.json` and `de.json`;
- the label of the quirk under `selector.quirk.options.<quirk_id>`;
- the translations of every issue key your `check_configuration` can return, under `issues`, with the placeholders `name`, `underlying`, `quirk` and the ones you add.

## Expected tests

Tests use `pytest-homeassistant`. A pull request for a quirk includes, under `tests/quirks/test_<quirk_id>.py`:

- the detection of the device (`match_device`) for each integration supported, and of models that must not match;
- `discover_entities` on simulated devices registered in the device and entity registries;
- for every hook, the exact service calls and values, in order, with the time advanced by `async_fire_time_changed` when the quirk waits;
- the cases that go wrong: unavailable entity, missing attribute, cancellation in the middle of a treatment, an error from a service call;
- `check_configuration`: each issue appears and disappears;
- `async_startup`, and `async_stop` in the middle of a treatment.

The registry tests (`tests/test_registry.py`) already check that identifiers are unique and that every quirk declares its roles and options. Look at `tests/quirks/test_sonoff_trv_zbt.py` and `tests/common.py` (simulated device, fake runtime) as a model.

Run the whole suite before opening the pull request:

```bash
pip install -r requirements_test.txt
pytest
```

## Documentation

Add `docs/quirks/<quirk_id>.md` (why the quirk exists, supported setups, device and VTherm settings, options, how to verify it) and a line in the quirks table of `README.md`, `README.fr.md` and `README.de.md`. If a section of the page would only hold a single callout, write it as plain text instead.

Add a line under `## [Unreleased]` of `CHANGELOG.md` for any change a user or a contributor would notice.

## Releasing

The repository is the source of the version: a release commit sets it, and the tag only starts the release. The step-by-step procedure is the skill [`.agents/skills/release/SKILL.md`](.agents/skills/release/SKILL.md) (`.claude/skills/release/SKILL.md` points to it).

- **Tag**: `v<major>.<minor>.<patch>` with an optional pre-release suffix (`v0.3.0`, `v0.3.0-beta2`, `v1.0.0-rc.1`), no build metadata, no PEP 440 form such as `v0.4.0.alpha1`. A tag with a suffix gives a pre-release. A stable tag must be on the history of `main`.
- **Release commit** `chore: release <version>`: sets the `version` of `custom_components/vtherm_quirks/manifest.json` and turns the content of `## [Unreleased]` of `CHANGELOG.md` into a `## [<version>]` section. It is pushed to a branch `release/<version>`, where the CI runs, then `main` is fast-forwarded to it and the same commit is tagged.
- **What `.github/workflows/release.yml` does**: `validate` checks the tag format, that the tag equals the manifest version, that a stable tag is on `main`, and that the changelog has a non-empty section for the version; `ci` runs `ci.yml` (`hacs`, `hassfest`, `python`, `ui`, `package`); `package` builds the UI module (Node, `npm ci`, `npm run build`), then `vtherm_quirks.zip` with `scripts/package_release.sh`, then checks it with `scripts/check_release_archive.py`; `publish` creates the GitHub Release, published and not a draft, with the changelog section followed by the notes that GitHub generates. A rerun on an existing Release only replaces the archive. The workflow never changes a file, a branch or a tag.

Check locally before tagging:

```bash
RELEASE_TAG=v<version> python scripts/validate_release_tag.py
RELEASE_TAG=v<version> python scripts/extract_changelog_notes.py
(cd ui && npm ci && npm run build)
bash scripts/package_release.sh
python scripts/check_release_archive.py dist/vtherm_quirks.zip
```

A tag that failed is never moved or deleted: release the next version instead.
