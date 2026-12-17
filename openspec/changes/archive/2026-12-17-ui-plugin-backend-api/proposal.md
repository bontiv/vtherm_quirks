# Proposal

## Why

Issue #11 asks for a UI plugin so that quirks can be configured from vtherm_dashboard. The browser cannot read or write the config entries of this integration, and the only way to change them today is the Home Assistant config flow. The dashboard needs a server side first: a set of administrator-only commands that list, create, change and delete the quirks of one thermostat, backed by the same validation as the config flow.

Home Assistant sets an integration up only when it has a config entry. A user with no quirk yet would have no commands and no UI plugin, and so no way to create the first quirk from the dashboard. This change therefore adds a singleton service entry, "Dashboard integration", that guarantees an instance of the integration, and a repair that asks the users of an existing installation to create it.

This is change 1 of 3. Order: `ui-plugin-backend-api` (this one), then `ui-plugin-skeleton-ci`, then `ui-plugin-quirk-forms`. Nothing here is visible to a user until change 3 ships; the commands are usable (and tested) on their own through any websocket client.

## What Changes

- **Service entry.** A singleton entry of the domain (fixed unique id, title "Dashboard integration"), created by the first config flow. Later flows add the quirk entries (one per VTherm), as today. The user cannot delete it from the dashboard; deleting it in Home Assistant withdraws the commands and the UI plugin.
- **Repair for an updated installation.** At startup, when quirk entries exist and the service entry is missing, disabled or failed, a fixable repair asks the user to create the service; its fix runs the config flow (the `import` step) and the repair disappears once the service exists. Texts in English, French and German. Existing quirk entries are not changed.
- **Config flow order.** The first step decides: no service entry means the service is created; otherwise the existing quirk steps run unchanged.
- New module of services shared by the config flow and the websocket commands: validation of a quirk configuration, detection of the compatible quirks (`compatible_quirks`, `match_device`), discovery of the entities by role, create, update and delete of a quirk, a per-entry lock and a revision token.
- New websocket commands `vtherm_quirks/...`, administrators only: list, thermostat (read), candidates, describe (option descriptors), create, update, delete, status (live state and current alerts). They exist while the service entry is loaded.
- New step `import` of the config flow: creates the service entry (repair), or the first quirk entry of a thermostat (UI), with the same validation as the services.
- The options flow and the user flow write through the same services. Their quirk steps, fields and results do not change.
- Serialization of `options_schema()` of each quirk into a JSON descriptor (walking the schema and calling `selector.serialize()`, no library), with labels and descriptions read from `translations/*.json` in the language asked by the browser.
- `vtherm_api` minimum goes from 0.10.0 to 0.13.1 and the Home Assistant minimum from 2025.1 to 2026.9 (manifest, `hacs.json`, test requirements, READMEs, CONTRIBUTING, repair text in three languages, CI comment, CHANGELOG line).
- The manager exposes the alerts of its quirks through a public method.

All decisions are the user's; `design.md` names each one. No question is left open.

## Capabilities

### New Capabilities
- `dashboard-service-entry`: the singleton service entry, the config flow order, the repair for an installation that has quirk entries but no service, and the migration (none).
- `quirk-config-api`: the administrator-only websocket commands that read and change the quirks of a thermostat, their answers and their errors.
- `quirk-options-descriptors`: the JSON description of the entity roles and the options of a quirk, with translated labels, built from the quirk schema.
- `quirk-config-flow`: the shared validation and write path used by the config flow, the options flow, the `import` step and the websocket commands, including concurrency and the effect of a write on the running thermostat; and the new minimum of `vtherm_api`.

### Modified Capabilities

## Impact

- New: `custom_components/vtherm_quirks/quirk_config.py` (services), `descriptors.py`, `websocket.py`.
- Changed: `hacs.json`, `config_flow.py` (service step, import step, writes through the services), `__init__.py` (`async_setup`, `async_remove_entry`, service branch of setup and unload, version texts), `repairs.py` (service repair and its fix flow), `manager.py` (public alerts method, public `find_vtherm_entity` moved from `__init__.py`), `const.py`, `manifest.json`, `requirements_test.txt`, the three READMEs, `CONTRIBUTING.md`, the three translation files (service, repair, abort reasons, version text), `.github/workflows/ci.yml` (comment), `CHANGELOG.md`.
- Tests: `tests/test_quirk_config.py`, `tests/test_websocket.py`, `tests/test_descriptors.py`, `tests/test_service_entry.py`, additions to `tests/test_config_flow.py` and a helper in `tests/common.py`; the existing flow tests start from a state with the service entry.
- No new dependency. No front-end code. Estimated size: about 950 lines of Python, about 850 lines of tests, about 90 tests.
- **Behavior change to note:** the first config flow creates the service, not a quirk entry.
