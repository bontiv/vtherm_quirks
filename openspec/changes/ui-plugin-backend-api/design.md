# Design

Part 1 of 3 of issue #11 (milestone 0.4). Next: `ui-plugin-skeleton-ci` (registration, `ui/` project, CI, release), then `ui-plugin-quirk-forms` (the screens). This change has no front-end code and registers nothing in the dashboard.

Labels used in this document:
- **DECISION** taken by the user.
- **RECOMMENDATION (awaiting confirmation)**: the default used by these proposals until the user confirms or changes it.
- **OPEN QUESTION**: not settled, needs the user.

## Context

Observed in the code (main, 0.4.0-beta1):
- One config entry per Versatile Thermostat (VTherm). Data: `target_vtherm_unique_id` (the VTherm entry id) and `quirks`, a map from the underlying entity id to `{quirk, entities, options}` (`const.py`). The unique id of the entry is the VTherm entry id, so there is at most one entry per thermostat.
- `config_flow.py` has a mixin with three steps per underlying (`quirk`, `entities`, `options`), shared by the user flow (create) and the options flow (replace the whole `quirks` map; it aborts with `no_quirk_selected` when nothing is chosen).
- `BaseQuirk` gives `match_device`, `discover_entities`, `entity_roles` (key, domains, required), `options_schema` and `resolve_options`. The registry gives `compatible_quirks(entry_infos)` (underlying type and scope) and `detect_quirk`.
- Six quirks, about twelve options, three selector types: `BooleanSelector`, `NumberSelector` (min, max, step, unit, mode) and `SelectSelector` (with a `translation_key`).
- Option and role texts are in `translations/{en,fr,de}.json`: `config.step.options.data` / `data_description`, `config.step.entities.data` / `data_description`, `selector.<translation_key>.options`, `selector.quirk.options`. Repair texts are in `issues.<key>`.
- `__init__.py` registers a listener on the entry (`add_update_listener`) that checks the entry and reloads **the VTherm** (not the entry of the integration). Unloading the entry also reloads the VTherm. This is what resets the counters of the quirks: the reload rebuilds the manager and its quirk instances.
- The manager reads the quirks from the entry at `post_init`, and collects the alerts of the running quirks in `_collect_issues()` (private). The alerts are published in the issue registry with the scope `vtherm_<unique_id>`; entry-level alerts (unknown, incompatible) with the scope `entry_<entry_id>`.
- The integration has no `async_setup`; it only has `async_setup_entry`.

## Goals / Non-Goals

Goals: a server API that lists, creates, updates and deletes quirks with the validation of the flow; schema-driven descriptors; no regression of the flows; the minimum of `vtherm_api` at 0.13.1.

Non-goals: the dashboard registration, the TypeScript project, the CI (change 2); any screen (change 3); a new quirk or a change of a quirk; a migration of the stored data (none is needed).

## Decisions

### D1. A service layer, `quirk_config.py` (DECISION: common layer for the flow and the websocket)
Pure functions and coroutines on `hass`, no websocket or flow type in their signatures:
- `validate_quirk_conf(hass, vtherm_entry, underlying, conf) -> (clean_conf, errors)`: the rules of the spec `quirk-config-flow`. Options go through `quirk.resolve_options`; a `vol.Invalid` is turned into `errors[option_key]` using the path of the error. Entities: keys must be roles; domain read from the entity id; required roles filled. Existence of the entity in the registry is **not** required (a disabled or missing entity is reported later by the quirk repairs, as today).
- `async_candidates(hass, vtherm_entry)`: per underlying, `compatible_quirks`, `detect_quirk` on `get_device_of_entity`, and `discover_entities` per compatible quirk.
- `async_create_quirk`, `async_update_quirk`, `async_delete_quirk`: take the lock of the entry, check the revision, write once with `async_update_entry` (or create through the `import` flow, or `async_remove` for the last quirk), and return a result with `changed`.
- `entry_revision(entry)`: a hash of the canonical JSON of `entry.data["quirks"]`. Sent to the browser by `thermostat`, sent back by `update` and `delete`.
- `async_get_state(hass, vtherm_id)`: the data of the commands `thermostat` and `status`.

The options flow `_async_finish` and the `import` step call these functions; the three flow steps and their forms stay as they are. Rejected: calling the flows from the websocket commands. A flow is an interactive state machine for forms, so it cannot take a partial change (one underlying) without replaying every step.

### D2. Websocket commands, in `websocket.py`
Names `vtherm_quirks/list`, `thermostat`, `candidates`, `describe`, `create`, `update`, `delete`, `status`. All decorated with `require_admin` and `async_response`. The voluptuous schema of each command lists its fields; unknown fields are refused (DECISION: administrators only, server-side validation, no free write). Registration is in a new `async_setup(hass, config)`, guarded by a flag in `hass.data[DOMAIN]`, with `CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)`. Also called from `async_setup_entry`, because tests and some setups load an entry without `async_setup`; the guard makes it idempotent.

Errors: protocol errors use `send_error` with a code (`thermostat_not_found`, `not_eligible`, `quirk_not_compatible`, `underlying_not_found`, `already_configured`, `quirk_not_configured`, `stale_revision`). A validation failure is a **result** with `saved: false` and an `errors` map, so that a form can place each message by its field (same convention as `vtherm_follow_device_changes`). The `stale_revision` error returns no text to parse; the browser re-reads with `thermostat`.

The answer of a write is the new `thermostat` payload plus `saved`, `changed`, `reload_scheduled`. The VTherm reload is asynchronous (`_schedule_vtherm_reload`), so right after a write the state of the quirks can still be the old one; the browser polls `status` (change 3).

### D3. Concurrency between the flow and the websocket
There is one entry per thermostat and two writers: the options flow (replaces the whole `quirks` map from a snapshot taken when the flow started) and the commands. The design:
- One `asyncio.Lock` per entry id in `hass.data[DOMAIN]`, taken by every service write, including the final write of the options flow.
- The options flow stops replacing the whole map from its snapshot: at the end it applies **only the underlyings it touched** through the service, so a UI write to another underlying while the flow was open is not erased. An underlying that the flow left unchanged is not written.
- The commands carry a `revision`. A stale revision is refused. The options flow does not carry one (a flow is a human sequence of steps that can last minutes); its last-writer-wins on the underlyings it touched is accepted.
- Creating the first quirk goes through the `import` flow, whose unique id (the VTherm entry id) makes two simultaneous creations safe: the second aborts with `already_configured`, which the command maps to `already_configured` (a retry then goes through `create` on the existing entry).

### D4. Reload after a write (DECISION: saving resets the counters)
No new mechanism: `async_update_entry` fires the existing update listener, which reloads the targeted VTherm only. A write that leaves the data equal does not fire the listener, so no reload (`changed: false`). Deleting the last quirk removes the entry; `async_unload_entry` already reloads the VTherm. The entry of the integration itself is not reloaded by a write. No change to `__init__.py` for this.

### D5. Thermostat without an entry
`thermostat` answers with `entry_id: null`, `revision` of the empty map, and the underlyings with no quirk. `create` then goes through the `import` step. A VTherm that is eligible but with no entry is the normal starting state, not an error. A VTherm with no compatible quirk answers `eligible: false` and `create` is refused with `not_eligible`.

### D6. Which thermostats (DECISION: only `over_climate` and `over_valve` in the UI)
The visibility is decided by the front end (change 3). The server rule stays `compatible_quirks` (it is the rule of the config flow); a command for an `over_switch` thermostat answers `eligible: false` because no quirk is compatible with it today. If a future quirk supports `over_switch`, the server accepts it and only the front-end condition needs to change.

### D7. Option descriptors from the schema (DECISION: schema-driven form)
`descriptors.py` serializes `options_schema()` with `voluptuous_serialize.convert(schema, custom_serializer=cv.custom_serializer)` (the same function Home Assistant uses to send flow forms to its frontend; it comes with Home Assistant, so no dependency) and maps the result to a stable contract of our own, so that the browser does not depend on a Home Assistant format:

```json
{
  "quirk": "sonoff_trv_zbt",
  "title": "Sonoff TRV-ZBT",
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
A selector outside the three types gives `type: "unsupported"` and a test over the registry fails (the guard that makes a future quirk author add support). Rejected: a hand-written descriptor per quirk (twelve fields to keep in sync with the schema and the flow); a custom component per quirk now (kept as the later extension, see D9).

**How the labels reach the browser (DECISION: schema-driven; the mechanism is mine, not confirmed).** The server reads the translations of the integration with `async_get_translations(hass, language, "config", [DOMAIN])` and `"selector"`, and puts the resolved `label` and `description` in each descriptor, for the language sent in the request (the browser sends `hass.language`; default: the language of Home Assistant). English is the fallback. Why not bundle them in the TypeScript catalogs: the texts would exist twice (flow and UI), drift, and the fr and de files already exist and are reviewed. Consequence: a descriptor is language-dependent, so the browser asks again when the user changes language. Placeholders such as `{underlying}` are not used in `data` and `data_description`; a test checks that no description has an unfilled placeholder. The UI chrome (titles, buttons, confirmations) is not in these files and lives in the TypeScript catalog (change 3). Repair titles and descriptions are rendered server side the same way from `issues.<key>`, with the placeholders of the issue, so that the front end never formats them.

### D8. Status and alerts
The manager gets a public `current_issues()` (the content of `_collect_issues()` plus the entry-level alerts), and `state_of(underlying)` giving `running`, `not_started`, `not_configured` (missing required role, from `_missing_roles`) or `ignored`. The command finds the manager through the climate entity (`get_feature_manager(FACTORY_NAME)`, the same lookup as `_find_vtherm_entity`) and falls back to `async_check_entry`-style alerts when the manager is not there. Reading is cheap and synchronous, so the browser can poll every few seconds.

### D9. Extension by a custom component (DECISION: possible later)
The descriptor carries an optional `"component": null` at quirk level. A later change can set a tag name for one quirk and the form of change 3 will draw that element in place of the generic form. Nothing else is built now.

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
| `CHANGELOG.md` | one line under `## [Unreleased]`, `### Changed`: the minimum of `vtherm_api` goes to 0.13.1 |
| `custom_components/vtherm_quirks/__init__.py:28` (comment) and `:176` (error log) | text "0.13.1" |

Left as they are because they state **when a contract was added**, not what is required: `CONTRIBUTING.md:62`, `quirks/base.py:133`, `manager.py:390`, `tests/test_manager.py:99` and `:505`, `docs/quirks/sonoff_trvzb.md:14`, and `CHANGELOG.md:63` (history of a past release), and the archived and active OpenSpec files.

**`hooks_available()` (RECOMMENDATION, awaiting confirmation): keep it, unchanged.** With `requirements` at 0.13.1, Home Assistant installs a satisfying `vtherm_api` or refuses to set the integration up, so the check cannot fail in a supported install, but it also costs nothing and its repair `hooks_unavailable` covers a broken or pinned environment. Removing it means deleting the issue, its three translations and three tests, which is a cleanup unrelated to issue #11. Only its texts change (D10 table). What does go: no `getattr` guard is added around `register_ui_plugin` (change 2), because 0.13.1 provides it since 0.11.0.

### D11. Effect on a running quirk when it is deleted
The VTherm reload calls the stop of each quirk (`async_stop`: listeners removed, background tasks cancelled). The quirk does not write the device back to a neutral state. A device can keep the last value a quirk wrote (for example a closing degree or a TRV mode). This is the same as removing the entry today. The confirmation text of change 3 says so, and `docs/quirks/` will list what each quirk leaves behind (OPEN QUESTION 4).

### D12. No entry means no integration loaded: the first entry
Home Assistant sets an integration up only when it has a config entry (or a YAML key). With zero entries, `async_setup` does not run, so the commands do not exist and, in change 2, the UI plugin is not registered. Consequence: **the very first quirks entry must be created with Home Assistant's "Add integration" (the existing flow)**; after that the integration is loaded and the dashboard can create entries for other thermostats through the `import` step. This is a property of Home Assistant, not of this design, and it is documented in change 3 (OPEN QUESTION 1).

## Decisions awaiting confirmation (recommendations)

- **R1. Saving goes through `save_actions: "component"`** (change 3 applies it; here it means the commands write the entry directly and never the VTherm configuration draft).
- **R2. Deleting the last quirk of a thermostat removes the entry** (spec: Delete a quirk). The alternative, an entry with an empty map, is refused by the flow today (`no_quirk_selected`) and would leave an entry that does nothing.
- **R3. The first quirk of a thermostat is created by the `import` step.**
- **R4. `hooks_available()` kept** (D10).
- **R5. Revision token for UI writes; last-writer-wins on touched underlyings for the options flow** (D3).

## Open questions (for the user)

1. A user with no entry at all cannot see the section (D12). Accept and document, or add a way to set the integration up without an entry (for example a YAML key `vtherm_quirks:`, or an automatic discovery entry)? Recommendation: accept and document for 0.4.0.
2. Is one quirk per underlying enough? The stored structure allows one. Recommendation: yes, no change.
3. Should `status` also be pushed (a subscription) instead of polled? Recommendation: poll; the alerts change at the pace of a thermostat cycle.
4. Should a quirk restore the device on deletion? Not today (D11). Recommendation: document only.
5. Should an entity given by the browser be required to exist in the entity registry? Recommendation: no, as in the flow (the quirk reports a missing or disabled entity as a repair).

## Risks / Trade-offs

- A UI write resets the counters of the quirks of that thermostat (DECISION). Two quick saves give two reloads; the second write of the same data is a no-op.
- The options flow is re-written to apply per-underlying changes. The existing flow tests must pass unchanged; this is the main regression risk and the first test written.
- `voluptuous_serialize` output depends on Home Assistant. The mapping to our own contract is covered by a test per quirk (descriptor round trip), and the weekly CI run catches a Home Assistant release that changes it.
- Translation lookup is asynchronous and cached by Home Assistant; the first call per language loads the files.
- Python tests do not run on Windows (Home Assistant needs `fcntl`). They run in Docker on that platform, in CI on Linux.

## Migration

None. Stored entries keep their structure; the manifest minimum only affects the installed `vtherm_api` (Home Assistant upgrades it from the integration requirement).
