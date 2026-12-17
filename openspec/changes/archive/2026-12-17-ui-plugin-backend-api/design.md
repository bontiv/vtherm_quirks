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

Goals: Home Assistant 2026.9 as the minimum (D16); a server API that lists, creates, updates and deletes quirks with the validation of the flow; schema-driven descriptors; a singleton service entry so that the API and the UI plugin always exist; a repair for existing installations; no regression of the quirk steps of the flows; `vtherm_api` 0.13.1.

Non-goals: the dashboard registration and the TypeScript project (change 2); any screen (change 3); a new quirk or a change of a quirk; a migration of stored quirk entries (none is needed).

## Decisions

### D1. A service layer, `quirk_config.py` (DECISION: common layer for the flow and the websocket)
Pure functions and coroutines on `hass`, no websocket or flow type in their signatures:
- `validate_quirk_conf(hass, vtherm_entry, underlying, conf) -> (clean_conf, errors)`: the rules of the spec `quirk-config-flow`. Options go through `quirk.resolve_options`; a `vol.Invalid` becomes `errors[option_key]` using the path of the error. Entities: keys must be roles; the entity id format is checked with `cv.entity_id` and its domain is read from it; required roles filled. The existence of the entity in the registry is **not** required (DECISION; a disabled or missing entity is reported later by the quirk repairs, as today).
- `async_candidates(hass, vtherm_entry)`: per underlying, `compatible_quirks`, `detect_quirk` on `get_device_of_entity`, and `discover_entities` per compatible quirk.
- `async_create_quirk`, `async_update_quirk`, `async_delete_quirk`: take the lock of the VTherm (D3), check the revision, write once with `async_update_entry` (or create through the `import` flow, or `async_remove` for the last quirk), and return a result with `changed`.
- `entry_revision(entry)` and the `changed` flag: computed on the **resolved** configuration, not on the raw stored one. Each quirk of the map is normalised first (its options go through `resolve_options`, so defaults are filled and `1` and `1.0` are the same value; keys sorted), then hashed as canonical JSON. A `NumberSelector` returns floats and the flow stores what the user typed, so comparing raw data would give false changes and useless reloads of the thermostat. An entry whose stored options are invalid is hashed with the defaults the manager would use (the manager already falls back to the defaults).
- `quirk_entries(hass)`, `service_entry(hass)` and `service_usable(hass)`: the entries of the domain split by kind, and whether the service is usable (D12). Every loop over `async_entries(DOMAIN)` and every `_async_current_entries()` in the code goes through them.
- `find_vtherm_entity(hass, unique_id)`: the lookup of the climate entity of a VTherm, today the private `_find_vtherm_entity` of `__init__.py`. It moves to `manager.py` (next to `find_config_entry`) and becomes public, so that `websocket.py` and `quirk_config.py` never import `__init__.py` (which imports them: a circular import). `__init__.py` imports it from `manager.py`.
- `async_get_state(hass, vtherm_id)`: the data of the commands `thermostat` and `status`.

The options flow `_async_finish` and the `import` step call these functions; the three quirk steps and their forms stay as they are. Rejected: calling the flows from the websocket commands (a flow is an interactive state machine and cannot take a partial change of one underlying).

### D2. Websocket commands, in `websocket.py`
Names `vtherm_quirks/list`, `thermostat`, `candidates`, `describe`, `create`, `update`, `delete`, `status`. All are decorated with `require_admin` and `async_response`, and their voluptuous schema lists their fields; unknown fields are refused (DECISION: administrators only, server-side validation, no free write). Identifiers are strings of bounded length (`cv.entity_id` for entities). The optional `language` of `describe`, `thermostat`, `candidates` and `status` must match `^[a-z]{2,3}(-[A-Za-z0-9]{2,8})*$` (and at most 35 characters) in the schema; otherwise the request is refused as invalid before any lookup. The browser sends the language of the user, and it ends up in `async_get_translations` and in a translation file name, so it is never used as given. A language that matches but has no file gives the English texts. A write is validated before any entry is touched.

**Registration is tied to the service entry (DECISION).** The commands are registered once per process, by the setup of the service entry (D12), which exists from task 2.3 of this change (with a hook that registers the commands, empty until `websocket.py` exists), guarded by a flag in `hass.data[DOMAIN]`. Home Assistant has no way to unregister a websocket command, so each handler first checks that the service entry is loaded and otherwise answers the error `service_unavailable`. A removed or unloaded service entry therefore withdraws the commands in effect, and a new service entry brings them back without a restart. There is no "no entry" case any more.

Errors: protocol errors use `send_error` with a code (`service_unavailable`, `thermostat_not_found`, `not_eligible`, `quirk_not_compatible`, `underlying_not_found`, `already_configured`, `quirk_not_configured`, `stale_revision`). A validation failure is a **result** with `saved: false` and an `errors` map, so that a form can place each message by its field (the convention of `vtherm_follow_device_changes`).

The answer of a write is the new `thermostat` payload plus `saved`, `changed`, `reload_scheduled`. The VTherm reload is asynchronous, so right after a write the state can still be the old one; the browser reads `status` at an interval (DECISION: polled, not pushed).

### D3. Concurrency between the flow and the websocket
There is one quirk entry per thermostat and two writers: the options flow (today it replaces the whole `quirks` map from a snapshot) and the commands.
- **One `asyncio.Lock` per VTherm id** (the id of the VTherm entry, which is also the unique id of its quirk entry), in `hass.data[DOMAIN]`. It is taken by every service write: create, update, delete, and the final write of the options flow. The lock is by VTherm and not by entry because the first quirk of a thermostat has no entry yet, and two creates for two underlyings of a thermostat without entry must be serialized too.
- **Two simultaneous creates (DECISION).** Under the lock, `create` re-reads the entry. The first one creates the entry through the `import` step. The second runs after it, finds the entry, and adds its underlying like an update would; it succeeds. The abort `already_configured` of the `import` step can only come from a flow that ran outside the lock (a user adding the entry by hand at the same moment); the service then re-reads once and retries as an add. The command answers `already_configured` only when the **underlying** has a quirk, and nothing else uses that code.
- **The commands carry a `revision`** (computed on the resolved configuration, D1); a stale one is refused with `stale_revision`. The options flow carries none (a human sequence of steps that can last minutes): last writer wins, but only on the underlyings it touched.
- **What "touched" means (DECISION).** The flow keeps a snapshot of the entry quirks when it starts. At its end, for each underlying of the VTherm (the queue it walked) it has a decision: a quirk configuration, or `none`. An underlying is **touched** when its decision differs from the snapshot (a new or changed quirk, or `none` where the snapshot had a quirk, which deletes the quirk of that underlying; this is the behavior of today and the test `test_options_flow_can_switch_to_none` keeps passing). An underlying that is in the snapshot but no longer in the underlying list of the VTherm is also touched and is deleted, as today (the current code replaces the whole map, which cleans it). An underlying whose decision equals the snapshot is not written, so a UI write made to it while the flow was open survives. The abort `no_quirk_selected` stays: when every decision is `none`, the flow aborts before writing, as today.
- **Entry removed while the options flow is open.** The deletion of the last quirk by the UI removes the entry. Reading the code of Home Assistant (`config_entries.py`, `_async_update_entry`): `async_update_entry` raises `UnknownEntry` when the entry is no longer in the entries, and does not change anything when the data is equal. The service catches `UnknownEntry` and the flow aborts with `entry_removed` (a new reason, three languages). A test covers it (Home Assistant also aborts the flows of a removed entry in some versions; the test accepts either, the point is that nothing is written and nothing raises).
- Creating the first quirk goes through the `import` step, whose unique id (the VTherm entry id) makes two simultaneous creations safe.
### D4. Reload after a write (DECISION: saving resets the counters)
No new mechanism: `async_update_entry` fires the existing update listener, which reloads the targeted VTherm only. A write that leaves the data equal fires nothing (`changed: false`). Deleting the last quirk of a thermostat removes **its quirk entry** (DECISION); `async_unload_entry` already reloads the VTherm. This never concerns the service entry.

### D5. Thermostat without a quirk entry
`thermostat` answers with `entry_id: null`, the revision of the empty map and the underlyings without quirk. `create` then goes through the `import` step (DECISION). A VTherm with no compatible quirk answers `eligible: false` and `create` is refused with `not_eligible`.

### D6. Which thermostats (DECISION: only `over_climate` and `over_valve` in the UI)
The visibility is decided by the front end (change 3). The server rule stays `compatible_quirks`. A thermostat over a switch answers `eligible: false` because no quirk is compatible with it today.

### D7. Option descriptors from the schema (DECISION: schema-driven form)
`descriptors.py` walks `options_schema().schema` itself, with no library, and builds a stable contract of our own so that the browser does not depend on a Home Assistant format. For each key of the schema (a `vol.Required` or `vol.Optional` marker): the key name is `str(marker)`, `required` is `isinstance(marker, vol.Required)`, the default is `marker.default()` when it is not `vol.UNDEFINED`, and the type and the parameters come from `selector.serialize()` of the value, which is the public method of every Home Assistant selector (it returns `{"selector": {"number": {...}}}`, `{"selector": {"boolean": {}}}` or `{"selector": {"select": {...}}}`). `entity_roles()` gives the entity roles.

Why no library: `voluptuous_serialize` is not guaranteed on the Home Assistant that the tests run on. Home Assistant 2026.9 and later require `probatio`, not `voluptuous-serialize`, and install `probatio` under the name `voluptuous`; the flow of Home Assistant uses `probatio.to_field_list`. A module that imports `voluptuous_serialize` would not import. `selector.serialize()` and `str(marker)` exist in 2025.1 and in 2026.12, and the code of the quirks already uses only `vol.Schema`, `vol.Required` and the selectors, which work the same through the alias.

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
The `mode` of a number (`slider` or `box`) is kept in the descriptor because the form uses it (change 3, D5). A selector outside the three types gives `type: "unsupported"` and a test over the registry fails, so a future quirk author must add support. Rejected: a hand-written descriptor per quirk; a custom component per quirk now; a library (above).

**How the labels reach the browser (DECISION).** The server reads the translations of the integration with `async_get_translations(hass, language, "config", [DOMAIN])` and `"selector"`, and puts the resolved `label` and `description` in each descriptor, for the language sent in the request (validated, D2; default: the language of Home Assistant). English is the fallback. They are not copied into the TypeScript catalogs: the texts would exist twice and drift, and the fr and de files already exist. A descriptor depends on the language, so the browser asks again when the user changes language. A test checks that no description has an unfilled placeholder. The UI chrome (titles, buttons, confirmations) lives in the TypeScript catalog (change 3). Repair titles and descriptions are rendered by the server the same way from `issues.<key>`, with the placeholders of the issue. These texts hold values the user controls (the name of a thermostat, entity ids), so the front end must show them as text only (change 3, D10).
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
**Model.** One singleton entry of the domain, `unique_id = DOMAIN` (`"vtherm_quirks"`, the fixed identifier, as the global entry of Follow Device Changes), title `Dashboard integration`, data `{"service": true}` (constant `CONF_SERVICE`). It has no `target_vtherm_unique_id` and no `quirks`. Its role is to guarantee that the integration is always set up, so that the websocket commands (D2) and the UI plugin (change 2) exist even with no quirk. The quirk entries (one per VTherm) stay as they are. `service_entry(hass)` returns the entry whose data has `service`, whatever its state; `quirk_entries(hass)` returns the others (those with `target_vtherm_unique_id`); `service_usable(hass)` is true when the service entry exists, is not disabled (`disabled_by` is None) and is not in a failed state (`SETUP_ERROR`, `SETUP_RETRY`, `MIGRATION_ERROR`, `FAILED_UNLOAD`). A service entry that is `NOT_LOADED`, `SETUP_IN_PROGRESS` or `UNLOAD_IN_PROGRESS` counts as usable: those states are normal during a start or a reload and must not raise a repair.

**Where the code treats the two kinds apart.** Every place that reads an entry of the domain:
- `async_setup_entry`: a service entry branch first (D13); the existing body for quirk entries, unchanged.
- `async_unload_entry`: the service branch withdraws what it set up (change 2); the quirk branch counts only other **quirk** entries when it decides to unregister the factory (otherwise the service entry would keep the factory registered forever).
- `async_remove_entry` (new): re-evaluates the repair (D14).
- `_async_entry_updated`, `repairs.async_check_entry`, `find_config_entry`, `_candidate_vtherms` (which reads `_async_current_entries()`, `config_flow.py:207`), the debug log of `factory.supports` (`factory.py:44`) and the `list` command ignore the service entry (they only look at quirk entries). Task 2.1 greps for `async_entries(DOMAIN)` and for `_async_current_entries` and checks each hit.
- The options flow of the service entry is a stub that aborts with `service_no_options` (translated: quirks are edited in the dashboard). The title "Dashboard integration" is a fixed string, not translated (an entry title is data, not a translation key); this is accepted.

**What can delete it.** The user can delete it in Home Assistant (Settings, Devices and services). No websocket command and no flow of this change deletes it, and the deletion of the last quirk of a thermostat removes only that thermostat's quirk entry. If the service entry is deleted, the UI plugin and the commands are withdrawn (change 2 and D2), the quirk entries keep working, and the repair of D14 comes back as long as at least one quirk entry exists.

### D13. Config flow order (DECISION)
`async_step_user` is the first step and decides:
1. Service entry missing → `async_step_service`: a confirmation form with no field, whose description explains the service ("creates the Dashboard integration; add the integration again to add the quirks of a thermostat"). Submitting creates the service entry (`async_set_unique_id(DOMAIN)`, `_abort_if_unique_id_configured()`, `async_create_entry(title="Dashboard integration", data={"service": True})`).
2. Service entry present → the existing quirk flow: `user` (choose the VTherm) then, per underlying, `quirk`, `entities`, `options`. These steps, their fields, their placeholders and their results are unchanged, including the aborts `no_vtherm` and `no_quirk_selected`.
The `import` step has three kinds of data: `{"service": true}` creates the service entry with no form (used by the repair, D14); the data of a thermostat (`target_vtherm_unique_id`, `quirks`) creates a quirk entry after the validation of D1, and aborts with `service_missing` when the service entry does not exist; anything else aborts `invalid_import`.

### D14. Repair for an existing installation (DECISION)
**Detection.** `async_sync_service_issue(hass)` in `repairs.py`: when at least one quirk entry exists and the service is **not usable** (missing, disabled, or in a failed state, D12), create the issue `dashboard_service_missing` (severity warning, `is_fixable=True`, translation key of the same name); otherwise delete it. It is called:
- in `async_setup`, which Home Assistant runs once at startup, after the entries are read and before any entry is set up. This is the update case: quirk entries exist, the integration is set up because of them, there is no service entry. `async_setup` is added to `__init__.py` with `CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)`;
- in `async_remove_entry` of any entry of the domain (the service entry removed while quirk entries remain brings the repair back; the last quirk entry removed with no service takes it away);
- at the end of the setup of the service entry (the repair disappears by itself when the service exists), and at the end of the setup of a quirk entry (an entry added by the flow after the service was removed).
It is also called by an update listener on the service entry (a disable or an enable changes `disabled_by`) and at the end of the unload of the service entry. The function is idempotent, so the repeated calls are harmless. **One repair for the three cases (DECISION).** A disabled or failed service entry has the same consequence as a missing one (no commands, no UI plugin) and the same remedy (make the service work), so the same issue id and the same fix are used; the description names the three cases. A second issue id would double the texts for no gain. A fresh installation has no quirk entry, so the integration is not set up and the first flow creates the service (D13).

**Fix flow.** `repairs.py` gets `async_create_fix_flow(hass, issue_id, data)`, returning a `RepairsFlow` for `dashboard_service_missing`: step `init` goes to `confirm`, a form with no field whose text explains the service; on submit it acts on the state of the service entry: missing → `hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_IMPORT}, data={"service": True})`; disabled → `hass.config_entries.async_set_disabled_by(entry_id, None)`; failed → `hass.config_entries.async_reload(entry_id)`. It aborts the repair with `service_not_created` when the service is still not usable afterwards, and otherwise finishes with `async_create_entry(data={})`. Justification of the source: the repair already is the confirmation, so the source `user` (which would show the confirmation form of D13 a second time) is not used; the `import` step of the same config flow class creates the same entry through the same function, with no second form and no change of the entry created. The repair issue disappears by itself because the setup of the new entry runs `async_sync_service_issue`.
The issue is not fixable when the integration cannot create the entry (nothing today); other issues of the module stay `is_fixable=False`.

**Texts in en, fr and de** (`translations/*.json`):
- `issues.dashboard_service_missing.title`: "Dashboard integration service missing" / "Service d'intégration du dashboard manquant" / "Dashboard-Integrationsdienst fehlt".
- `issues.dashboard_service_missing.description`: states that the service is missing, disabled or failed, that quirks keep working, that the quirks cannot be configured in vtherm_dashboard until the service works, and that Fix creates, enables or reloads it.
- `issues.dashboard_service_missing.fix_flow.step.confirm.title` and `.description`, and `fix_flow.abort.service_not_created`.
- `config.step.service.title` and `.description`, `config.abort.service_missing`, `config.abort.invalid_import`, `options.abort.service_no_options`, `options.abort.entry_removed`.
The exact sentences are written and reviewed with the translations (task 3.3); the three languages are mandatory in the same commit, and hassfest checks the structure.

**Effect on the existing tests of the config flow** (`tests/test_config_flow.py`, 11 tests, 15 uses of `start_flow` or `MockConfigEntry`):
- Changes: every test of the quirk steps must start from a state where the service entry exists. A helper `add_service_entry(hass)` in `tests/common.py` (a `MockConfigEntry` with `unique_id` = DOMAIN and data `{"service": true}`, set up) is called by the existing fixture or at the top of those tests. Nothing else in them changes: the same steps, the same assertions, the same results.
- Must stay unchanged: the steps `user`, `quirk`, `entities`, `options`, their schemas and placeholders, `no_vtherm`, `no_quirk_selected`, `already_configured`, the options flow and its results, and the stored structure. The assertion that the first step is `user` with the VTherm choice holds once the service exists.
- New tests: first flow shows `service` and creates the service entry; a second `service` attempt aborts `already_configured`; after the service exists the flow shows `user`; the options flow of the service entry aborts `service_no_options`; an update with a **disabled** service entry (the quirk entries still run, the repair exists, the commands answer `service_unavailable`, enabling the service removes the repair); an update with a service entry in a failed state; **two browser tabs** (two `status` calls at the same time are both answered, no lock is held by a read); the options flow with `none`, with an underlying removed from the VTherm, and with the entry removed while the flow is open.
- Other test files: those that assert the content of the issue registry (`test_init.py`, `test_manager.py`, `test_duplicate_instances_preservation.py`) see the new repair when they set up quirk entries without a service entry; they either add the service entry or ignore that issue id (decided per file in task 3.4). The unload tests must still see the factory unregistered with the last quirk entry, with and without a service entry.

**Migration.** None for the data: existing quirk entries are not changed, `VERSION` stays 1, no step rewrites them, and the quirks keep running whether or not the service exists. The only visible effect of the update is the repair. Home Assistant offers the same repair to users who removed the service by hand.

### D15. Effect on the manager of the integration at startup
The service entry setup needs neither the hooks of `vtherm_api` nor VTherm: it registers the commands and (change 2) the UI plugin, then calls `async_sync_service_issue`. So `hooks_available()` stays a condition of the quirk entries only.

### D16. Minimum Home Assistant 2026.9 (DECISION)
The CI tests Python 3.14 (`ci.yml`), so Home Assistant 2026.9 or later in practice; the pinned minimum becomes the real one. **This change carries it** (it already owns the minimum of `vtherm_api`, so both minimums move together): `hacs.json` `homeassistant` goes from `2025.1.0` to `2026.9.0`; the three READMEs line "Home Assistant 2025.1 or later" (`README.md:45`, `README.fr.md:42`, `README.de.md:42`) goes to 2026.9; one line under `### Changed` of `## [Unreleased]` in `CHANGELOG.md` states both minimums. What the minimum changes in this design: `async_step_import` and the `RepairsFlow` of `homeassistant.components.repairs` exist in both versions, so nothing is gained or lost there; `websocket_api` (`require_admin`, `async_response`) is unchanged; `selector.serialize()` is public in both, and `voluptuous_serialize` is not available in 2026.9 and later (D7); the code keeps `import voluptuous as vol`, which Home Assistant 2026.9 and later provide through its alias. Nothing in the proposal needs a feature that only exists after 2026.9.
## Open questions

None. The first draft had five; the user replaced the first by D12 to D14 and took the recommendations for the others, now written above as decisions: one quirk per underlying, `status` polled, no restore of the device, no registry check of entities, and the documented-only deletion effect.

## Risks / Trade-offs

- **The first flow changes behavior.** Before: first flow creates a quirk entry. After: first flow creates the service, the second creates a quirk entry. Documentation, the README and the tests say it. Users who follow an old tutorial see a confirmation and then must add the integration again. The regression risk of the flow moves from the options flow to this first step; the steps after the service exist stay as they are and the existing tests keep their assertions.
- `async_remove_entry` and `async_setup` are new entry points of the integration; both only call idempotent functions.
- Home Assistant cannot unregister a websocket command, so after the removal of the service the commands stay registered and answer `service_unavailable` until the next restart; the UI plugin is withdrawn at once.
- The options flow is rewritten to apply per-underlying changes. The existing flow tests must pass unchanged (apart from the service entry helper); this is the first test written.
- `selector.serialize()` output depends on Home Assistant. A test per quirk checks the mapping, and the weekly CI run catches a Home Assistant release that changes it.
- A UI write resets the counters of the quirks of that thermostat (DECISION). Two quick saves give two reloads.
- Raising the Home Assistant minimum to 2026.9 excludes users on older Home Assistant; it matches what the CI already tests.
- Python tests do not run on Windows (Home Assistant needs `fcntl`). They run in Docker on that platform, in CI on Linux.

## Estimated size
About 950 lines of Python (900 before the review: the disabled and failed cases of the repair, the language pattern, the resolved revision, the retry of a create and the move of `find_vtherm_entity` add about 50) and about 850 lines of tests, about 90 tests (80 before: about 10 new for the disabled service, the options flow cases, the language pattern, the revision, two creates at once and two tabs).
