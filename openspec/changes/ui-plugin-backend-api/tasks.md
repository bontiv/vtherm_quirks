# Tasks

Python tests run in Docker on Windows (Home Assistant needs `fcntl`): `docker run --rm -v "${PWD}:/work" -w /work python:3.14 sh -c "pip install -q -r requirements_test.txt && python -m pytest -q --timeout=60"`. Read `design.md` first; this is change 1 of 3.

## 1. Minimum of vtherm_api

- [ ] 1.1 Set `vtherm_api>=0.13.1` in `manifest.json` and `requirements_test.txt` (comment included). Verify: `grep -rn "0\.10" custom_components requirements_test.txt README*.md CONTRIBUTING.md .github` only finds the lines that design D10 lists as historical.
- [ ] 1.2 Change the text of the repair `hooks_unavailable` in `en.json`, `fr.json` and `de.json`, the log message and the comment in `__init__.py`, the three READMEs, `CONTRIBUTING.md` line 39 and the comment of `ci.yml`. Verify: the existing test of `hooks_unavailable` passes and the three JSON files still parse.
- [ ] 1.3 Add one line under `### Changed` of `## [Unreleased]` in `CHANGELOG.md`. Verify: `python scripts/extract_changelog_notes.py` is not affected (the script test passes).

## 2. Service layer

- [ ] 2.1 Create `quirk_config.py` with `validate_quirk_conf`. Verify with `tests/test_quirk_config.py`: wrong entity domain, missing required role, option out of range, unknown option, unknown role, incompatible quirk, underlying not in the thermostat, central configuration refused.
- [ ] 2.2 Add `async_candidates`. Verify: detected quirk with discovered entities (Z2M and ZHA fixtures of `tests/common.py`), a thermostat over a switch gives no candidate.
- [ ] 2.3 Add the per-entry lock and `entry_revision`. Verify: two concurrent updates are applied in order and the second with the old revision is refused; the same data gives the same revision.
- [ ] 2.4 Add `async_create_quirk`, `async_update_quirk`, `async_delete_quirk` (no write when nothing changes; the last quirk removes the entry). Verify: the stored structure equals the structure of an entry made by the flow; `changed` false gives no VTherm reload; deleting the last quirk removes the entry and reloads the VTherm once.

## 3. Config flow

- [ ] 3.1 Add the step `import` and its abort reasons in the three translation files. Verify in `tests/test_config_flow.py`: creation, `already_configured`, invalid data, unique id equal to the VTherm entry id.
- [ ] 3.2 Make `_async_finish` of the options flow apply only the touched underlyings through the services. Verify: all existing tests of `test_config_flow.py` pass without edit, plus one test where a UI write to another underlying happens while the options flow is open and survives.

## 4. Descriptors

- [ ] 4.1 Create `descriptors.py` (serialization of `options_schema()` and `entity_roles()` into the contract of design D7). Verify with `tests/test_descriptors.py`: one parametrized test over `QUIRKS` (no `unsupported` field), types, bounds and defaults of `honeywell_evohome`, `sonoff_trv_zbt` (select) and `moes_trv601` (boolean).
- [ ] 4.2 Add the labels from the translation files with the fallback chain (language, English, key). Verify: `fr` and `de` texts, a missing key in `de` gives English, an unknown language gives English, no description has an unfilled placeholder.
- [ ] 4.3 Add the round-trip test. Verify: the defaults of every descriptor pass `resolve_options` and give the same values.

## 5. Manager and status

- [ ] 5.1 Add `current_issues()` and `state_of()` to `QuirksManager`, with `_collect_issues()` unchanged in behavior. Verify: the existing repair tests pass and a new test checks both methods.
- [ ] 5.2 Add the rendering of an alert (title and description from `issues.<key>`, placeholders filled, language of the request). Verify: an `entity_disabled` alert in English and French.

## 6. Websocket commands

- [ ] 6.1 Create `websocket.py` with `list`, `thermostat`, `candidates`, `describe`, with `async_setup` registering them once. Verify with `tests/test_websocket.py` (`hass_ws_client`): a non-administrator gets `unauthorized` on every command, an unknown field is refused, a thermostat without entry reads as empty, registration twice answers once.
- [ ] 6.2 Add `create`, `update`, `delete`. Verify: each error code of the spec, field errors as a result with `saved` false, the first quirk created through `import`, the last deletion removes the entry, a stale revision is refused, the update listener reloads the VTherm.
- [ ] 6.3 Add `status`. Verify: running quirk with an alert, thermostat not started, entry-level alert for an unknown quirk.
- [ ] 6.4 Run the whole Python suite in Docker. Verify: no existing test is edited except for the version text, and the count of new tests is about 60.

## 7. Documentation

- [ ] 7.1 Add the commands, their fields and their error codes to `CONTRIBUTING.md` (section on the integration architecture). Verify by reading it against the specs `quirk-config-api` and `quirk-options-descriptors`.
- [ ] 7.2 Add the `### For contributors` line of the changelog about the commands. Verify: `python scripts/extract_changelog_notes.py` still passes.
