# Design

Part 1 of 3 of issue #11 (milestone 0.4). Next: `ui-plugin-skeleton-ci` (registration, `ui/` project, CI, release), then `ui-plugin-quirk-forms` (the screens). This change has no front-end code and registers nothing in the dashboard, but it creates the service entry that the next change hangs the UI plugin on.

Labels used in this document: **DECISION** taken by the user (the recommendations of the first draft were all confirmed and are now decisions). There is no open question left (see the end).

## Context

Observed in the code (main, 0.4.0-beta1):
- One config entry per Versatile Thermostat (VTherm). Data: `target_vtherm_unique_id` (the VTherm entry id) and `quirks`, a map from the underlying entity id to `{quirk, entities, options}` (`const.py`). The unique id of the entry is the VTherm entry id, so there is at most one entry per thermostat.
- `config_flow.py` has a mixin with three steps per underlying (`quirk`, `entities`, `options`), shared by the user flow (create; first step `user` chooses the VTherm) and the options flow (replace the whole `quirks` map; it aborts with `no_quirk_selected` when nothing is chosen).
- `BaseQuirk` gives `match_device`, `discover_entities`, `entity_roles` (key, domains, required), `options_schema` and `resolve_options`. The registry gives `compatible_quirks(entry_infos)` and `detect_quirk`.
- Six quirks, about twelve options, three selector types: `BooleanSelector`, `NumberSelector` (min, max, step, unit, mode) and `SelectSelector` (with a `translation_key`).
- Option and role texts are in `translations/{en,fr,de}.json`: `config.step.options.data` / `data_description`, `config.step.entities.data` / `data_description`, `selector.<translation_key>.options`, `selector.quirk.options`. Repair texts are in `issues.<key>`.
- `__init__.py` has no `async_setup`. `async_setup_entry` assumes a quirk entry (`entry.data[CONF_TARGET_VTHERM_UNIQUE_ID]`). `async_unload_entry` counts the other loaded entries of the domain to decide whether to unregister the factory. An update listener reloads **the VTherm** (not the entry) when the data of an entry changes; unloading the entry also reloads the VTherm. This is what resets the counters of the quirks.
- `find_config_entry` and `_candidate_vtherms` read `target_vtherm_unique_id`, so an entry without that key is ignored by them.
- `repairs.py` holds the helpers that publish repairs (`async_sync_issues`, all `is_fixable=False`) and is the file Home Assistant imports as the repairs platform of the integration.
- The manager collects the alerts of the running quirks in `_collect_issues()` (private); entry-level alerts (unknown, incompatible) come from `async_check_entry`.
- Model: `vtherm_follow_device_changes` has a global entry with a fixed unique id that hosts the dashboard registration and the commands.

## Goals / Non-Goals

Goals: a server API that lists, creates, updates and deletes quirks with the validation of the flow; schema-driven descriptors; a singleton service entry so that the API and the UI plugin always exist; a repair for existing installations; no regression of the quirk steps of the flows; `vtherm_api` 0.13.1.

Non-goals: the dashboard registration and the TypeScript project (change 2); any screen (change 3); a new quirk or a change of a quirk; a migration of stored quirk entries (none is needed).

## Decisions

### D1. A service layer, `quirk_config.py` (DECISION: common layer for the flow and the websocket)
Pure functions and coroutines on `hass`, no websocket or flow type in their signatures:
- `validate_quirk_conf(hass, vtherm_entry, underlying, conf) -> (clean_conf, errors)`: the rules of the spec `quirk-config-flow`. Options go through `quirk.resolve_options`; a `vol.Invalid` becomes `errors[option_key]` using the path of the error. Entities: keys must be roles; domain read from the entity id; required roles filled. The existence of the entity in the registry is **not** required (DECISION; a disabled or missing entity is reported later by the quirk repairs, as today).
- `async_candidates(hass, vtherm_entry)`: per underlying, `compatible_quirks`, `detect_quirk` on `get_device_of_entity`, and `discover_entities` per compatible quirk.
- `async_create_quirk`, `async_update_quirk`, `async_delete_quirk`: take the lock of the entry, check the revision, write once with `async_update_entry` (or create through the `import` flow, or `async_remove` for the last quirk), and return a result with `changed`.
- `entry_revision(entry)`: a hash of the canonical JSON of `entry.data["quirks"]`.
- `quirk_entries(hass)` and `service_entry(hass)`: the entries of the domain split by kind (D12). Every loop over `async_entries(DOMAIN)` in the code goes through them.
- `async_get_state(hass, vtherm_id)`: the data of the commands `thermostat` and `status`.

The options flow `_async_finish` and the `import` step call these functions; the three quirk steps and their forms stay as they are. Rejected: calling the flows from the websocket commands (a flow is an interactive state machine and cannot take a partial change of one underlying).

### D2. Websocket commands, in `websocket.py`
Names `vtherm_quirks/list`, `thermostat`, `candidates`, `describe`, `create`, `update`, `delete`, `status`. All are decorated with `require_admin` and `async_response`, and their voluptuous schema lists their fields; unknown fields are refused (DECISION: administrators only, server-side validation, no free write).

**Registration is tied to the service entry (DECISION).** The commands are registered once per process, by the setup of the service entry (D12), guarded by a flag in `hass.data[DOMAIN]`. Home Assistant has no way to unregister a websocket command, so each handler first checks that the service entry is loaded and otherwise answers the error `service_unavailable`. A removed or unloaded service entry therefore withdraws the commands in effect, and a new service entry brings them back without a restart. There is no "no entry" case any more.

Errors: protocol errors use `send_error` with a code (`service_unavailable`, `thermostat_not_found`, `not_eligible`, `quirk_not_compatible`, `underlying_not_found`, `already_configured`, `quirk_not_configured`, `stale_revision`). A validation failure is a **result** with `saved: false` and an `errors` map, so that a form can place each message by its field (the convention of `vtherm_follow_device_changes`).

The answer of a write is the new `thermostat` payload plus `saved`, `changed`, `reload_scheduled`. The VTherm reload is asynchronous, so right after a write the state can still be the old one; the browser reads `status` at an interval (DECISION: polled, not pushed).

### D3. Concurrency between the flow and the websocket
One entry per thermostat and two writers: the options flow (today it replaces the whole `quirks` map from a snapshot) and the commands.
- One `asyncio.Lock` per entry id in `hass.data[DOMAIN]`, taken by every service write, including the final write of the options flow.
- The options flow applies **only the underlyings it touched**, through the service, so a UI write to another underlying while the flow was open is not erased. An unchanged underlying is not written.
- The commands carry a `revision`; a stale one is refused. The options flow carries none (a human sequence of steps that can last minutes): last writer wins on the underlyings it touched (DECISION).
- Creating the first quirk goes through the `import` step, whose unique id (the VTherm entry id) makes two simultaneous creations safe: the second aborts with `already_configured`.

### D4. Reload after a write (DECISION: saving resets the counters)
No new mechanism: `async_update_entry` fires the existing update listener, which reloads the targeted VTherm only. A write that leaves the data equal fires nothing (`changed: false`). Deleting the last quirk of a thermostat removes **its quirk entry** (DECISION); `async_unload_entry` already reloads the VTherm. This never concerns the service entry.

### D5. Thermostat without a quirk entry
`thermostat` answers with `entry_id: null`, the revision of the empty map and the underlyings without quirk. `create` then goes through the `import` step (DECISION). A VTherm with no compatible quirk answers `eligible: false` and `create` is refused with `not_eligible`.

### D6. Which thermostats (DECISION: only `over_climate` and `over_valve` in the UI)
The visibility is decided by the front end (change 3). The server rule stays `compatible_quirks`. A thermostat over a switch answers `eligible: false` because no quirk is compatible with it today.

### D7. Option descriptors from the schema (DECISION: schema-driven form)
`descriptors.py` serializes `options_schema()` with `voluptuous_serialize.convert(schema, custom_serializer=cv.custom_serializer)` (the function Home Assistant uses to send flow forms to its frontend; it comes with Home Assistant) and maps the result to a stable contract of our own:

```json
{
  "quirk": "sonoff_trv_zbt",
  "title": "Sonoff TRV-ZBT",
  "component": null,
  "entities": [{"key": "opening_degree", "domains": ["number"], "required": true,
                "label": "...", "description": "..."}],
  "options": [
    {"key": "delta", "type": "number", "required": true, "default": 1.0,
     "min": 0.2, "max": 5.0, "step": 0.2, "unit": "°C", "mode": "slider",
     "label": "Temperature delta", "description": "Gap between ..."},
    {"key": "temperature_source", "type": "select", "default": "local",
     "choices": [{"value": "local", "label": "Local (built-in sensor)"}], "label": "...", "description": "..."},
    {"key": "hot_step", "type": "boolean", "default": false, "label": "...", "description": "..."}
  ]
}
```
A selector outside the three types gives `type: "unsupported"` and a test over the registry fails, so a future quirk author must add support. Rejected: a hand-written descriptor per quirk; a custom component per quirk now.

**How the labels reach the browser (DECISION).** The server reads the translations of the integration with `async_get_translations(hass, language, "config", [DOMAIN])` and `"selector"`, and puts the resolved `label` and `description` in each descriptor, for the language sent in the request (the browser sends `hass.language`; default: the language of Home Assistant). English is the fallback. They are not copied into the TypeScript catalogs: the texts would exist twice and drift, and the fr and de files already exist. A descriptor depends on the language, so the browser asks again when the user changes language. A test checks that no description has an unfilled placeholder. The UI chrome (titles, buttons, confirmations) lives in the TypeScript catalog (change 3). Repair titles and descriptions are rendered by the server the same way from `issues.<key>`, with the placeholders of the issue.

### D8. Status and alerts
The manager gets a public `current_issues()` (the content of `_collect_issues()` plus the entry-level alerts) and `state_of(underlying)` giving `running`, `not_started`, `not_configured` (missing required role) or `ignored`. The command finds the manager through the climate entity (`get_feature_manager(FACTORY_NAME)`, the lookup of `_find_vtherm_entity`) and falls back to the entry-level alerts when the manager is absent. Reading is synchronous and cheap.

### D9. Extension by a custom component (DECISION: possible later)
The descriptor carries `"component": null` at quirk level. A later change can set a tag name and the form of change 3 will draw it in place of the generic options. Nothing else is built now. One quirk per underlying stays the model (DECISION).

### D10. Minimum `vtherm_api` 0.13.1 (DECISION)
Everything that cites 0.10.0 as the required version, found by `grep -n "0\.10"`:

| Where | Change |
| --- | --- |
| `custom_components/vtherm_quirks/manifest.json:12` | `vtherm_api>=0.13.1` |
| `requirements_test.txt:2` (comment) and `:5` | comment and `vtherm_api>=0.13.1` |
| `README.md:46`, `README.fr.md:43`, `README.de.md:43` | "0.10.0" becomes "0.13.1" |
| `CONTRIBUTING.md:39` | "(0.10.0 or later)" becomes "(0.13.1 or later)" |
| `translations/en.json:171`, `fr.json:171`, `de.json:171` | text of the repair `hooks_unavailable` |
| `.github/workflows/ci.yml:65` | comment "vtherm_api 0.13.1 ... must be published on PyPI" |
| `CHANGELOG.md` | one line under `## [Unreleased]`, `### Changed` |
| `custom_components/vtherm_quirks/__init__.py:28` (comment) and `:176` (error log) | text "0.13.1" |

Left as they are because they state **when a contract was added**, not what is required: `CONTRIBUTING.md:62`, `quirks/base.py:133`, `manager.py:390`, `tests/test_manager.py:99` and `:505`, `docs/quirks/sonoff_trvzb.md:14`, `CHANGELOG.md:63`, and the archived and active OpenSpec files.

**`hooks_available()` (DECISION): kept, unchanged.** With `requirements` at 0.13.1 the check cannot fail in a supported install, but it costs nothing and its repair covers a broken or pinned environment. Removing it is a cleanup unrelated to issue #11. Only its texts change. No `getattr` guard is added around `register_ui_plugin` (change 2).

### D11. Effect on a running quirk when it is deleted (DECISION: documented only)
The VTherm reload calls the stop of each quirk (listeners removed, background tasks cancelled). The quirk does not write the device back to a neutral state, so a device can keep the last value a quirk wrote (a closing degree, a TRV mode). This is what removing an entry does today. The confirmation text (change 3) and `docs/quirks/dashboard.md` say so; each quirk page lists what it leaves behind.

### D12. The service entry "Dashboard integration" (DECISION)
**Model.** One singleton entry of the domain, `unique_id = DOMAIN` (`"vtherm_quirks"`, the fixed identifier, as the global entry of Follow Device Changes), title `Dashboard integration`, data `{"service": true}` (constant `CONF_SERVICE`). It has no `target_vtherm_unique_id` and no `quirks`. Its role is to guarantee that the integration is always set up, so that the websocket commands (D2) and the UI plugin (change 2) exist even with no quirk. The quirk entries (one per VTherm) stay as they are. `service_entry(hass)` returns the entry whose data has `service`; `quirk_entries(hass)` returns the others (those with `target_vtherm_unique_id`).

**Where the code treats the two kinds apart.** Every place that reads an entry of the domain:
- `async_setup_entry`: a service entry branch first (D13); the existing body for quirk entries, unchanged.
- `async_unload_entry`: the service branch withdraws what it set up (change 2); the quirk branch counts only other **quirk** entries when it decides to unregister the factory (otherwise the service entry would keep the factory registered forever).
- `async_remove_entry` (new): re-evaluates the repair (D14).
- `_async_entry_updated`, `repairs.async_check_entry`, `find_config_entry`, `_candidate_vtherms` and the `list` command ignore the service entry (they only look at quirk entries).
- The options flow of the service entry is a stub that aborts with `service_no_options` (translated: quirks are edited in the dashboard).

**What can delete it.** The user can delete it in Home Assistant (Settings, Devices and services). No websocket command and no flow of this change deletes it, and the deletion of the last quirk of a thermostat removes only that thermostat's quirk entry. If the service entry is deleted, the UI plugin and the commands are withdrawn (change 2 and D2), the quirk entries keep working, and the repair of D14 comes back as long as at least one quirk entry exists.

### D13. Config flow order (DECISION)
`async_step_user` is the first step and decides:
1. Service entry missing → `async_step_service`: a confirmation form with no field, whose description explains the service ("creates the Dashboard integration; add the integration again to add the quirks of a thermostat"). Submitting creates the service entry (`async_set_unique_id(DOMAIN)`, `_abort_if_unique_id_configured()`, `async_create_entry(title="Dashboard integration", data={"service": True})`).
2. Service entry present → the existing quirk flow: `user` (choose the VTherm) then, per underlying, `quirk`, `entities`, `options`. These steps, their fields, their placeholders and their results are unchanged, including the aborts `no_vtherm` and `no_quirk_selected`.
The `import` step has three kinds of data: `{"service": true}` creates the service entry with no form (used by the repair, D14); the data of a thermostat (`target_vtherm_unique_id`, `quirks`) creates a quirk entry after the validation of D1, and aborts with `service_missing` when the service entry does not exist; anything else aborts `invalid_import`.

### D14. Repair for an existing installation (DECISION)
**Detection.** `async_sync_service_issue(hass)` in `repairs.py`: when at least one quirk entry exists and no service entry exists, create the issue `dashboard_service_missing` (severity warning, `is_fixable=True`, translation key of the same name); otherwise delete it. It is called:
- in `async_setup`, which Home Assistant runs once at startup, after the entries are read and before any entry is set up. This is the update case: quirk entries exist, the integration is set up because of them, there is no service entry. `async_setup` is added to `__init__.py` with `CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)`;
- in `async_remove_entry` of any entry of the domain (the service entry removed while quirk entries remain brings the repair back; the last quirk entry removed with no service takes it away);
- at the end of the setup of the service entry (the repair disappears by itself when the service exists), and at the end of the setup of a quirk entry (an entry added by the flow after the service was removed).
The function is idempotent, so the repeated calls are harmless. A fresh installation has no quirk entry, so the integration is not set up and the first flow creates the service (D13).

**Fix flow.** `repairs.py` gets `async_create_fix_flow(hass, issue_id, data)`, returning a `RepairsFlow` for `dashboard_service_missing`: step `init` goes to `confirm`, a form with no field whose text explains the service; on submit it calls `hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_IMPORT}, data={"service": True})`, aborts the repair with `service_not_created` when that flow does not end with a created entry, and otherwise finishes with `async_create_entry(data={})`. Justification of the source: the repair already is the confirmation, so the source `user` (which would show the confirmation form of D13 a second time) is not used; the `import` step of the same config flow class creates the same entry through the same function, with no second form and no change of the entry created. The repair issue disappears by itself because the setup of the new entry runs `async_sync_service_issue`.
The issue is not fixable when the integration cannot create the entry (nothing today); other issues of the module stay `is_fixable=False`.

**Texts in en, fr and de** (`translations/*.json`):
- `issues.dashboard_service_missing.title`: "Dashboard integration service missing" / "Service d'intégration du dashboard manquant" / "Dashboard-Integrationsdienst fehlt".
- `issues.dashboard_service_missing.description`: states that quirks keep working, that the quirks cannot be configured in vtherm_dashboard until the service is created, and that Fix creates it.
- `issues.dashboard_service_missing.fix_flow.step.confirm.title` and `.description`, and `fix_flow.abort.service_not_created`.
- `config.step.service.title` and `.description`, `config.abort.service_missing`, `config.abort.invalid_import`, `options.abort.service_no_options`.
The exact sentences are written and reviewed with the translations (task 3.3); the three languages are mandatory in the same commit, and hassfest checks the structure.

**Effect on the existing tests of the config flow** (`tests/test_config_flow.py`, 11 tests, 15 uses of `start_flow` or `MockConfigEntry`):
- Changes: every test of the quirk steps must start from a state where the service entry exists. A helper `add_service_entry(hass)` in `tests/common.py` (a `MockConfigEntry` with `unique_id` = DOMAIN and data `{"service": true}`, set up) is called by the existing fixture or at the top of those tests. Nothing else in them changes: the same steps, the same assertions, the same results.
- Must stay unchanged: the steps `user`, `quirk`, `entities`, `options`, their schemas and placeholders, `no_vtherm`, `no_quirk_selected`, `already_configured`, the options flow and its results, and the stored structure. The assertion that the first step is `user` with the VTherm choice holds once the service exists.
- New tests: first flow shows `service` and creates the service entry; a second `service` attempt aborts `already_configured`; after the service exists the flow shows `user`; the options flow of the service entry aborts `service_no_options`.
- Other test files: those that assert the content of the issue registry (`test_init.py`, `test_manager.py`, `test_duplicate_instances_preservation.py`) see the new repair when they set up quirk entries without a service entry; they either add the service entry or ignore that issue id (decided per file in task 3.4). The unload tests must still see the factory unregistered with the last quirk entry, with and without a service entry.

**Migration.** None for the data: existing quirk entries are not changed, `VERSION` stays 1, no step rewrites them, and the quirks keep running whether or not the service exists. The only visible effect of the update is the repair. Home Assistant offers the same repair to users who removed the service by hand.

### D15. Effect on the manager of the integration at startup
The service entry setup needs neither the hooks of `vtherm_api` nor VTherm: it registers the commands and (change 2) the UI plugin, then calls `async_sync_service_issue`. So `hooks_available()` stays a condition of the quirk entries only.

## Open questions

None. The first draft had five; the user replaced the first by D12 to D14 and took the recommendations for the others, now written above as decisions: one quirk per underlying, `status` polled, no restore of the device, no registry check of entities, and the documented-only deletion effect.

## Risks / Trade-offs

- **The first flow changes behavior.** Before: first flow creates a quirk entry. After: first flow creates the service, the second creates a quirk entry. Documentation, the README and the tests say it. Users who follow an old tutorial see a confirmation and then must add the integration again. The regression risk of the flow moves from the options flow to this first step; the steps after the service exist stay as they are and the existing tests keep their assertions.
- `async_remove_entry` and `async_setup` are new entry points of the integration; both only call idempotent functions.
- Home Assistant cannot unregister a websocket command, so after the removal of the service the commands stay registered and answer `service_unavailable` until the next restart; the UI plugin is withdrawn at once.
- The options flow is rewritten to apply per-underlying changes. The existing flow tests must pass unchanged (apart from the service entry helper); this is the first test written.
- `voluptuous_serialize` output depends on Home Assistant. A test per quirk checks the mapping, and the weekly CI run catches a Home Assistant release that changes it.
- A UI write resets the counters of the quirks of that thermostat (DECISION). Two quick saves give two reloads.
- Python tests do not run on Windows (Home Assistant needs `fcntl`). They run in Docker on that platform, in CI on Linux.

## Estimated size
About 900 lines of Python (it was 700: the service entry, the repair and its fix flow add about 200) and about 750 lines of tests, about 80 tests (it was 60: about 20 new for the service entry, the flow order, the repair and the fix flow).
