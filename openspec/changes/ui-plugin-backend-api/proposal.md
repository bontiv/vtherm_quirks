# Proposal

## Why

Issue #11 asks for a UI plugin so that quirks can be configured from vtherm_dashboard. The browser cannot read or write the config entries of this integration, and the only way to change them today is the Home Assistant config flow. The dashboard needs a server side first: a set of administrator-only commands that list, create, change and delete the quirks of one thermostat, backed by the same validation as the config flow.

This is change 1 of 3. Order: `ui-plugin-backend-api` (this one), then `ui-plugin-skeleton-ci`, then `ui-plugin-quirk-forms`. Nothing here is visible to a user until change 3 ships; the commands are usable (and tested) on their own through any websocket client.

## What Changes

- New module of services shared by the config flow and the websocket commands: validation of a quirk configuration, detection of the compatible quirks of a thermostat (`compatible_quirks`, `match_device`), discovery of the entities by role, create, update and delete of a quirk, a per-entry lock and a revision token.
- New websocket commands `vtherm_quirks/...`, administrators only: list, thermostat (read), candidates, describe (option descriptors), create, update, delete, status (live state and current alerts).
- New step `import` of the config flow, used to create the first quirk of a thermostat that has no entry. It runs the same validation as the services.
- The options flow and the user flow write through the same services. Their steps, fields and results do not change.
- Serialization of `options_schema()` of each quirk into a JSON descriptor, with labels and descriptions read from `translations/*.json` in the language asked by the browser.
- `vtherm_api` minimum goes from 0.10.0 to 0.13.1 (manifest, test requirements, READMEs, CONTRIBUTING, repair text in three languages, CI comment, CHANGELOG line).
- The manager exposes the alerts of its quirks through a public method, so that the status command does not read private state.

Decisions of the user, recommendations awaiting confirmation and open questions are named in `design.md`.

## Capabilities

### New Capabilities
- `quirk-config-api`: the administrator-only websocket commands that read and change the quirks of a thermostat, their answers and their errors.
- `quirk-options-descriptors`: the JSON description of the entity roles and the options of a quirk, with translated labels, built from the quirk schema.
- `quirk-config-flow`: the shared validation and write path used by the config flow, the options flow, the `import` step and the websocket commands, including concurrency and the effect of a write on the running thermostat; and the new minimum of `vtherm_api`.

### Modified Capabilities

## Impact

- New: `custom_components/vtherm_quirks/quirk_config.py` (services), `descriptors.py`, `websocket.py`.
- Changed: `config_flow.py` (import step, writes through the services), `__init__.py` (`async_setup` registers the commands once; message and comment of the version), `manager.py` (public alerts method), `const.py` (command names, error codes), `manifest.json`, `requirements_test.txt`, the three READMEs, `CONTRIBUTING.md`, the three translation files (repair text and the abort reasons of the import step), `.github/workflows/ci.yml` (comment), `CHANGELOG.md`.
- Tests: `tests/test_quirk_config.py`, `tests/test_websocket.py`, `tests/test_descriptors.py`, additions to `tests/test_config_flow.py`.
- No new dependency (`voluptuous_serialize` and the websocket API come with Home Assistant). No front-end code. Estimated size: about 700 lines of Python, about 600 lines of tests, about 60 tests.
