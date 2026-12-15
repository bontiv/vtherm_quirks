# Tasks

Python tests run in Docker on Windows (Home Assistant needs `fcntl`): `docker run --rm -v "${PWD}:/work" -w /work python:3.14 sh -c "pip install -q -r requirements_test.txt && python -m pytest -q --timeout=60"`. Read `design.md` first; this is change 1 of 3. Each task depends only on the tasks above it.

## 1. Minimum versions

- [x] 1.1 Set `vtherm_api>=0.13.1` in `manifest.json` and `requirements_test.txt` (comment included). Verify: `grep -rn "0\.10" custom_components requirements_test.txt README*.md CONTRIBUTING.md .github` only finds the lines that design D10 lists as historical.
- [x] 1.2 Change the text of the repair `hooks_unavailable` in `en.json`, `fr.json` and `de.json`, the log message and the comment in `__init__.py`, the three READMEs, `CONTRIBUTING.md` line 39 and the comment of `ci.yml`. Verify: the existing test of `hooks_unavailable` passes and the three JSON files still parse.
- [x] 1.3 Set `homeassistant` to `2026.9.0` in `hacs.json` and change "Home Assistant 2025.1 or later" to 2026.9 in `README.md:45`, `README.fr.md:42` and `README.de.md:42` (design D16). Verify: `grep -rn "2025\.1" hacs.json README*.md` finds nothing and the check `hacs` of the CI passes.
- [x] 1.4 Add one line under `### Changed` of `## [Unreleased]` in `CHANGELOG.md` for both minimums (`vtherm_api` 0.13.1, Home Assistant 2026.9). Verify: the test of the changelog script passes.

## 2. Service entry and config flow order

- [x] 2.1 Add `CONF_SERVICE`, the service title and `service_entry(hass)`, `quirk_entries(hass)`, `service_usable(hass)`; move `_find_vtherm_entity` from `__init__.py` to `manager.py` as the public `find_vtherm_entity`; make every loop over the entries of the domain use the helpers. Verify: `grep -rn "async_entries(DOMAIN)\|_async_current_entries" custom_components` lists only the helpers and the places of design D12 (`config_flow.py:207`, `factory.py:44` included); `websocket.py` and `quirk_config.py` do not import `__init__`; a test of `service_usable` covers missing, disabled, failed and loading states.
- [x] 2.2 Add the `import` step with the data kind `{"service": true}` (creation with no form) and the abort `invalid_import`. Verify in `tests/test_service_entry.py`: service import creates the entry with the unique id `vtherm_quirks`; a second one aborts `already_configured`; unknown data aborts `invalid_import`. The thermostat data kind comes in 5.1.
- [x] 2.3 Add the service branch of `async_setup_entry` and `async_unload_entry` (no hooks check, no factory), with a call to `async_register_commands(hass)` that does nothing until 8.1 and a call point for the UI plugin of change 2; make the quirk unload count only other quirk entries; make the options flow of the service entry abort `service_no_options`. Verify: with a service and one quirk entry, unloading the quirk entry unregisters the factory; unloading the service leaves the quirk entry loaded; the service options flow aborts.
- [x] 2.4 Add `async_step_service` and the decision of `async_step_user` (service missing: confirmation then create; present: the quirk flow). Verify: first flow shows `service` and creates only the service entry; a second attempt aborts `already_configured`; with the service present the first step is `user`.
- [x] 2.5 Update the existing tests: add `add_service_entry(hass)` to `tests/common.py` and call it where a test starts the quirk flow or relies on the first step `user`. Verify: all 11 tests of `test_config_flow.py` keep their assertions and pass; no assertion about steps, fields, placeholders, aborts or results is edited.

## 3. Repair for an existing installation

- [x] 3.1 Add `async_setup` (with `CONFIG_SCHEMA`), `async_remove_entry`, an update listener on the service entry and `async_sync_service_issue` in `repairs.py`, called at startup, on removal, on enable and disable, at the end of the unload of the service and at the end of the setup of an entry. Verify in `tests/test_service_entry.py`: quirk entries without service create the issue; no entry creates none; removing the service brings it back; removing the last quirk entry deletes it; repeated calls create one issue; a service entry that is loading at startup never creates it.
- [x] 3.2 Add the disabled and failed cases. Verify: a disabled service entry with quirk entries creates the repair, the quirks keep running and the commands answer `service_unavailable`; enabling it deletes the repair; a failed setup creates it; an update with a disabled service entry is a regression test of its own.
- [x] 3.3 Add `async_create_fix_flow` with the confirmation and the three actions (create through `flow.async_init` with the source `import`, enable, reload) and the abort `service_not_created`. Verify: each action leaves a usable service and no repair; closing without confirming changes nothing; the fix of a stale issue ends cleanly.
- [x] 3.4 Write the texts in `en.json`, `fr.json` and `de.json`: `config.step.service`, `config.abort.service_missing` and `invalid_import`, `options.abort.service_no_options` and `entry_removed`, `issues.dashboard_service_missing` (title, description for the three cases, `fix_flow` confirm and abort). Verify: a test compares the key sets of the three files; hassfest passes in the CI.
- [x] 3.5 Fix the tests that assert the content of the issue registry (`test_init.py`, `test_manager.py`, `test_duplicate_instances_preservation.py`): add the service entry or ignore the id `dashboard_service_missing`, one choice per file. Verify: the suite passes and no assertion about the quirk issues is weakened.
- [x] 3.6 Add the migration test. Verify: an installation with two quirk entries and no service keeps both entries unchanged (same data, same quirks running) before and after the fix.

## 4. Service layer

- [x] 4.1 Create `quirk_config.py` with `validate_quirk_conf` (entity format with `cv.entity_id`). Verify with `tests/test_quirk_config.py`: wrong entity domain, malformed entity id, missing required role, option out of range, unknown option, unknown role, incompatible quirk, underlying not in the thermostat, central configuration refused.
- [x] 4.2 Add `async_candidates`. Verify: detected quirk with discovered entities (Z2M and ZHA fixtures of `tests/common.py`), a thermostat over a switch gives no candidate.
- [x] 4.3 Add the lock per VTherm id and `entry_revision` on the resolved configuration. Verify: two concurrent updates are applied in order and the second with the old revision is refused; the same data gives the same revision; `1` and `1.0` give the same revision and `changed` false.
- [x] 4.4 Add `async_create_quirk`, `async_update_quirk`, `async_delete_quirk` (no write when nothing changes; the last quirk removes the thermostat entry and never the service entry; `UnknownEntry` caught). Verify: the stored structure equals the structure of an entry made by the flow; `changed` false gives no VTherm reload; deleting the last quirk removes the entry, reloads the VTherm once, and the service entry stays loaded; two creates at once for two underlyings of a thermostat without entry both succeed; two creates for the same underlying give one `already_configured`.

## 5. Import of a thermostat and options flow

- [x] 5.1 Add the thermostat data kind to the `import` step. Verify in `tests/test_config_flow.py`: thermostat import, `service_missing`, `already_configured`, unique id equal to the VTherm entry id, the retry as an add when the flow outside the lock created the entry first.
- [x] 5.2 Make `_async_finish` of the options flow apply only the touched underlyings through the services (design D3). Verify: the existing options-flow tests pass without edit (including `test_options_flow_can_switch_to_none`); new tests: an underlying removed from the VTherm is deleted, everything `none` aborts `no_quirk_selected`, a UI write to another underlying while the flow is open survives, the entry removed while the flow is open writes nothing and aborts `entry_removed`.

## 6. Descriptors

- [x] 6.1 Create `descriptors.py`: walk `options_schema().schema` (marker `str`, `Required` or `Optional`, `.default()`) and call `selector.serialize()` on each selector; keep the display mode; no `voluptuous_serialize`. Verify with `tests/test_descriptors.py`: the module imports on the Home Assistant of the tests; one parametrized test over `QUIRKS` (no `unsupported` field; one descriptor per option; `sonoff_trv_zbt` has six options); types, bounds, defaults and modes of `honeywell_evohome` (`box`), `sonoff_trv_zbt` (`slider`, select) and `moes_trv601` (boolean).
- [x] 6.2 Add the labels from the translation files with the fallback chain (language, English, key). Verify: `fr` and `de` texts, a missing key in `de` gives English, a well-formed unknown language gives English, no description has an unfilled placeholder.
- [x] 6.3 Add the round-trip test. Verify: the defaults of every descriptor pass `resolve_options` and give the same values.

## 7. Manager and status

- [x] 7.1 Add `current_issues()` and `state_of()` to `QuirksManager`, with `_collect_issues()` unchanged in behavior. Verify: the existing repair tests pass and a new test checks both methods.
- [x] 7.2 Add the rendering of an alert (title and description from `issues.<key>`, placeholders filled, language of the request). Verify: an `entity_disabled` alert in English and French.

## 8. Websocket commands

- [x] 8.1 Create `websocket.py` with `list`, `thermostat`, `candidates`, `describe` and `async_register_commands` (called by 2.3), with the check of the usable service in every handler and the `language` pattern in the schemas. Verify with `tests/test_websocket.py` (`hass_ws_client`): a non-administrator gets `unauthorized` on every command, an unknown field is refused, an invalid language (`../en`) is refused, a thermostat without entry reads as empty, registration twice answers once, `service_unavailable` after the service is removed or disabled, `list` does not show the service entry.
- [x] 8.2 Add `create`, `update`, `delete`. Verify: each error code of the spec, field errors as a result with `saved` false, the first quirk created through `import`, the last deletion removes the thermostat entry only, a stale revision is refused, the update listener reloads the VTherm.
- [x] 8.3 Add `status`. Verify: running quirk with an alert, thermostat not started, entry-level alert for an unknown quirk, two `status` requests at once are both answered.
- [x] 8.4 Run the whole Python suite in Docker. Verify: no existing test is edited except for the version text, the service entry helper (2.5) and the choices of 3.5; about 90 new tests.

## 9. Documentation

- [x] 9.1 Add the commands, their fields, their error codes and the service entry to `CONTRIBUTING.md`, and a note in the three READMEs that the first flow creates the service. Verify by reading against the specs.
- [x] 9.2 Add the `### Changed` line (the first flow creates the Dashboard integration service; a repair asks existing installations to create it) and the `### For contributors` line (commands) to `CHANGELOG.md`. Verify: the changelog script test passes.
