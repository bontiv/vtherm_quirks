# Tasks

Python tests run in Docker on Windows (Home Assistant needs `fcntl`): `docker run --rm -v "${PWD}:/work" -w /work python:3.14 sh -c "pip install -q -r requirements_test.txt && python -m pytest -q --timeout=60"`. Read `design.md` first; this is change 1 of 3.

## 1. Minimum of vtherm_api

- [ ] 1.1 Set `vtherm_api>=0.13.1` in `manifest.json` and `requirements_test.txt` (comment included). Verify: `grep -rn "0\.10" custom_components requirements_test.txt README*.md CONTRIBUTING.md .github` only finds the lines that design D10 lists as historical.
- [ ] 1.2 Change the text of the repair `hooks_unavailable` in `en.json`, `fr.json` and `de.json`, the log message and the comment in `__init__.py`, the three READMEs, `CONTRIBUTING.md` line 39 and the comment of `ci.yml`. Verify: the existing test of `hooks_unavailable` passes and the three JSON files still parse.
- [ ] 1.3 Add one line under `### Changed` of `## [Unreleased]` in `CHANGELOG.md`. Verify: the test of the changelog script passes.

## 2. Service entry and config flow order

- [ ] 2.1 Add `CONF_SERVICE`, the service title and `service_entry(hass)` / `quirk_entries(hass)` (`quirk_config.py` or `const.py`), and make every loop over `async_entries(DOMAIN)` use them (`__init__.py`, `config_flow.py`, `repairs.py`, `manager.py`). Verify: a grep for `async_entries(DOMAIN)` lists only those two helpers and the places design D12 names.
- [ ] 2.2 Add `async_step_service` and the decision of `async_step_user` (service missing: confirmation then create with unique id `vtherm_quirks`; present: the quirk flow). Verify in `tests/test_service_entry.py`: first flow shows `service` and creates only the service entry; second attempt aborts `already_configured`; with the service present the first step is `user`.
- [ ] 2.3 Add the service branch of `async_setup_entry` and `async_unload_entry` (no hooks check, no factory), make the quirk unload count only other quirk entries, and make the options flow of the service entry abort `service_no_options`. Verify: with a service and one quirk entry, unloading the quirk entry unregisters the factory; unloading the service leaves the quirk entry loaded; the service options flow aborts.
- [ ] 2.4 Update the existing tests: add `add_service_entry(hass)` to `tests/common.py` and call it where a test starts the quirk flow or relies on the first step `user`. Verify: all 11 tests of `test_config_flow.py` keep their assertions and pass; no assertion about steps, fields, placeholders, aborts or results is edited.

## 3. Repair for an existing installation

- [ ] 3.1 Add `async_setup` (with `CONFIG_SCHEMA`), `async_remove_entry` and `async_sync_service_issue` in `repairs.py`, called at startup, on removal and at the end of the setup of an entry. Verify in `tests/test_service_entry.py`: quirk entries without service create the issue; no entry creates none; removing the service brings it back; removing the last quirk entry deletes it; repeated calls create one issue.
- [ ] 3.2 Add `async_create_fix_flow` with the confirmation, the call to `flow.async_init` with the source `import` and `{"service": true}`, and the abort `service_not_created`. Verify: confirming creates and loads the service and the issue is gone; closing without confirming creates nothing; the fix of a stale issue (service created meanwhile) ends cleanly.
- [ ] 3.3 Write the texts in `en.json`, `fr.json` and `de.json`: `config.step.service`, `config.abort.service_missing` and `invalid_import`, `options.abort.service_no_options`, `issues.dashboard_service_missing` (title, description, `fix_flow` confirm and abort). Verify: a test compares the key sets of the three files; hassfest passes in the CI.
- [ ] 3.4 Fix the tests that assert the content of the issue registry (`test_init.py`, `test_manager.py`, `test_duplicate_instances_preservation.py`): add the service entry or ignore the id `dashboard_service_missing`, one choice per file. Verify: the suite passes and no assertion about the quirk issues is weakened.
- [ ] 3.5 Add the migration test. Verify: an installation with two quirk entries and no service keeps both entries unchanged (same data, same quirks running) before and after the fix.

## 4. Service layer

- [ ] 4.1 Create `quirk_config.py` with `validate_quirk_conf`. Verify with `tests/test_quirk_config.py`: wrong entity domain, missing required role, option out of range, unknown option, unknown role, incompatible quirk, underlying not in the thermostat, central configuration refused.
- [ ] 4.2 Add `async_candidates`. Verify: detected quirk with discovered entities (Z2M and ZHA fixtures of `tests/common.py`), a thermostat over a switch gives no candidate.
- [ ] 4.3 Add the per-entry lock and `entry_revision`. Verify: two concurrent updates are applied in order and the second with the old revision is refused; the same data gives the same revision.
- [ ] 4.4 Add `async_create_quirk`, `async_update_quirk`, `async_delete_quirk` (no write when nothing changes; the last quirk removes the thermostat entry and never the service entry). Verify: the stored structure equals the structure of an entry made by the flow; `changed` false gives no VTherm reload; deleting the last quirk removes the entry, reloads the VTherm once, and the service entry stays loaded.

## 5. Config flow import and options flow

- [ ] 5.1 Add the `import` step with its three kinds of data and the aborts. Verify in `tests/test_config_flow.py`: service import, thermostat import, `service_missing`, `already_configured`, `invalid_import`, unique id equal to the VTherm entry id.
- [ ] 5.2 Make `_async_finish` of the options flow apply only the touched underlyings through the services. Verify: the existing options-flow tests pass without edit, plus one test where a UI write to another underlying happens while the options flow is open and survives.

## 6. Descriptors

- [ ] 6.1 Create `descriptors.py` (serialization of `options_schema()` and `entity_roles()` into the contract of design D7). Verify with `tests/test_descriptors.py`: one parametrized test over `QUIRKS` (no `unsupported` field), types, bounds and defaults of `honeywell_evohome`, `sonoff_trv_zbt` (select) and `moes_trv601` (boolean).
- [ ] 6.2 Add the labels from the translation files with the fallback chain (language, English, key). Verify: `fr` and `de` texts, a missing key in `de` gives English, an unknown language gives English, no description has an unfilled placeholder.
- [ ] 6.3 Add the round-trip test. Verify: the defaults of every descriptor pass `resolve_options` and give the same values.

## 7. Manager and status

- [ ] 7.1 Add `current_issues()` and `state_of()` to `QuirksManager`, with `_collect_issues()` unchanged in behavior. Verify: the existing repair tests pass and a new test checks both methods.
- [ ] 7.2 Add the rendering of an alert (title and description from `issues.<key>`, placeholders filled, language of the request). Verify: an `entity_disabled` alert in English and French.

## 8. Websocket commands

- [ ] 8.1 Create `websocket.py` with `list`, `thermostat`, `candidates`, `describe`, registered once by the setup of the service entry, with the check of the loaded service in every handler. Verify with `tests/test_websocket.py` (`hass_ws_client`): a non-administrator gets `unauthorized` on every command, an unknown field is refused, a thermostat without entry reads as empty, registration twice answers once, `service_unavailable` after the service is removed, `list` does not show the service entry.
- [ ] 8.2 Add `create`, `update`, `delete`. Verify: each error code of the spec, field errors as a result with `saved` false, the first quirk created through `import`, the last deletion removes the thermostat entry only, a stale revision is refused, the update listener reloads the VTherm.
- [ ] 8.3 Add `status`. Verify: running quirk with an alert, thermostat not started, entry-level alert for an unknown quirk.
- [ ] 8.4 Run the whole Python suite in Docker. Verify: no existing test is edited except for the version text, the service entry helper (2.4) and the choices of 3.4; about 80 new tests.

## 9. Documentation

- [ ] 9.1 Add the commands, their fields, their error codes and the service entry to `CONTRIBUTING.md`, and a note in the three READMEs that the first flow creates the service. Verify by reading against the specs.
- [ ] 9.2 Add the `### Changed` line (the first flow creates the Dashboard integration service; a repair asks existing installations to create it) and the `### For contributors` line (commands) to `CHANGELOG.md`. Verify: the changelog script test passes.
