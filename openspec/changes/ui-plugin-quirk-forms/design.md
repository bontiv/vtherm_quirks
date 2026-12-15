# Design

Part 3 of 3 of issue #11. Before: `ui-plugin-backend-api` (commands, descriptors, `import`, the service entry "Dashboard integration" and its repair, `vtherm_api` 0.13.1) and `ui-plugin-skeleton-ci` (`ui/` project, registration, CI, release). This change is the front end only and adds no Python.

Labels: **DECISION** (taken by the user; the recommendations of the first draft were all confirmed). There is no open question left.

## Context

Dashboard 0.4.0 contract used here (from `docs/plugins/` and the SDK):
- A `thermostat_config` contribution is a custom element that receives `hass`, `thermostatId` (the **config entry id** of the VTherm, equal to our `target_vtherm_unique_id`), `values`, `draft`, `language` and others. Its `visible` function receives `thermostatType` (`over_switch`, `over_climate`, `over_valve`). Its `status` function is synchronous and returns `complete`, `off`, `inherited` or `incomplete { missing }`.
- `save_actions: "component"` makes the component draw its own actions; the draft belongs to the configuration entry of the thermostat. The documentation says a tab "that writes by itself" is allowed: the draft does not know the write, `draft.dirty` stays false, and the component owns its errors and must ask a confirmation before a write that is hard to undo.
- Fields are drawn with `ha-selector`, described by `FieldDefinition` and `selectorOf(field)`, after `ensureHaControls()`, with a plain-control fallback. The SDK gives `FIELD_HELP_ELEMENT` for a help button.
- `hass.callWS(message)` calls a websocket command; the fake `hass` of the SDK answers with `setWebSocketHandler`.
- Texts: `defineTranslations(en, { fr, de })`; the English catalog gives the keys; a `language` property makes the element redraw.

## Goals / Non-Goals

Goals: list, create, edit, delete quirks of a thermostat from the dashboard, schema-driven, with the server as the only validator; alerts shown and refreshed; tests with the fake dashboard.

Non-goals: a custom component for a single quirk; a change of any quirk; a subscription push; editing the thermostat settings that quirks report in their alerts (the alert text says what to change).

## Decisions

### D1. Files in `ui/src/`
| File | Role |
| --- | --- |
| `api.ts` | Typed client of the eight commands over `hass.callWS`; one function each; maps error codes to a small union. |
| `section.ts` | `vtherm-quirks-section`: reads, holds the state, shows cards, polls the status while connected. |
| `quirk-card.ts` | `vtherm-quirks-card`: one underlying (quirk summary, state, alerts, actions). |
| `quirk-form.ts` | `vtherm-quirks-form`: create and edit; entities and generic options. |
| `option-field.ts` | One descriptor to one `ha-selector` (with fallback input) and its error text. |
| `confirm.ts` | The delete confirmation (a `ha-dialog` with a fallback). |
| `status-cache.ts` | Module-level map `thermostatId` to the last status, read by the `status` function of the contribution. |
| `translations.ts` | Catalog (English, French, German). |

### D2. The contribution (DECISIONS 7 and 8)
```ts
{ id: "vtherm_quirks.tab.main", title: "tab.title", icon: "mdi:tune-vertical",
  component: "vtherm-quirks-section", placement: { after: "core_tpi.tab.main" },
  save_actions: "component",
  visible: ({ thermostatType }) => thermostatType === "over_climate" || thermostatType === "over_valve",
  status: ({ thermostatId }) => statusOf(thermostatId) }
```
Visibility: DECISION 7. `save_actions: "component"` (DECISION), because the draft writes the VTherm configuration, not ours; the section draws its own buttons and never touches the draft (spec: "The thermostat draft is not touched").

### D3. Status in the menu
`status` is synchronous and cannot call the server. The section writes the result of each read into `status-cache.ts`; the function reads the cache: no entry gives `undefined` (no status). Mapping: no quirk → `off`; quirks, all configured, no alert → `complete`; quirks with a missing required entity → `incomplete { missing: n }`. DECISION: no prefetch; the status appears only after the section was opened once.

### D4. Reading and refreshing
On connect (and when `thermostatId` or `language` changes): `vtherm_quirks/thermostat` and `vtherm_quirks/describe` (all quirks compatible with the thermostat) with `language`, and `vtherm_quirks/candidates` only when a create form opens (it runs the device discovery). `vtherm_quirks/status` every 10 seconds while connected and while `document.visibilityState` is visible, one request at a time; after a write, every 2 seconds up to 30 seconds or until the state of the written underlying is no longer `not_started`. A failed refresh keeps the last data and shows the "not up to date" notice. The timer is cleared in `disconnectedCallback`. Descriptors are cached per language in the element.

### D5. Generic form (DECISION: schema-driven; custom component later)
`option-field.ts` maps a descriptor to a `FieldDefinition` (`boolean`, `number` or `integer` when the step is an integer, `select`) and uses `selectorOf`; the label and the description come from the descriptor (`label`, `helper`), the number unit from `unit`. The form holds a local draft object per quirk, compares it with the stored values to enable Save, and sends the whole options object (the server validates and fills defaults). `unsupported` fields are listed read-only and omitted from the request (the server keeps defaults for missing keys). Entity roles use an `entity` field with `domains` of the role; required roles block Save; the discovery prefill comes from `candidates`. A quirk change in the create form drops the previous quirk's entities and options. Later extension: if a descriptor carries `component` (change 1, D9), the form draws that element in place of the generic options. Not built now.

### D6. Saving
One command per user action: create, update (with the `revision` read), delete (with the `revision`). While the request runs the buttons are disabled. On `saved: false` the `errors` map is shown by field (`entities.<role>` for roles). On `stale_revision` or `already_configured` the section reads again and shows a notice; the form keeps the typed values in memory so the user can reapply them (the form is closed, not silently resubmitted). The notice "saving restarts the quirks of this thermostat and resets their counters" is the DECISION 2 made visible. The answer of a write is the new state, used at once; the status polling follows (D4).

### D7. Creating and deleting (DECISIONS)
Deleting the last quirk of a thermostat removes the quirk entry of that thermostat (change 1, D4): the UI says nothing about entries; the user sees "no quirk". It never removes the service entry "Dashboard integration", which the section cannot see or change. Creating the first quirk uses the `import` step on the server (change 1, D5): the UI sends the same `create`. The confirmation text for a delete says that the thermostat restarts its quirks and that the device keeps the last values written to it.

### D8. Translations (English required)
English is complete; French and German are complete for titles, actions, notices, states and errors (they are short; the test fails on a key that is not in English, and checks the fallback, as the sample does). Labels and descriptions of options, roles, choices and alerts come from the server in the language of `hass.language`, so they are not in this catalog. The `language` property is declared so that the element redraws on a language change.

### D9. Documentation
`docs/quirks/dashboard.md`: what the section does, the requirements (dashboard 0.4.0 or later, an administrator, and the service "Dashboard integration"), what the service is and why it exists (the first flow creates it, the next flows add the quirks of a thermostat; the section and the commands exist while it does), the repair that an updated installation sees and how to fix it, what happens if the service is deleted in Home Assistant (the section disappears at the next page load, the quirks keep running, the repair comes back), the restart and counters notice, what a delete leaves on a device, how to read alerts, and how a contributor adds an option to a quirk (it appears in the form with no front-end change, as long as it is a boolean, number or select). A line in each README quirk or features section.

## Open questions

None. Settled by the user: the first-entry limit of the first draft is gone (the service entry always exists, change 1 D12), the quirk cards are independent with one save per card, no prefetch of the menu status, the description of an option is the helper text of its control (no help button), and a simple confirmation for a delete.

## Risks / Trade-offs

- The section depends on the service entry: if a user deletes it in Home Assistant, the section and the commands are gone until the repair (change 1) is fixed. The documentation says so.
- `ha-selector` and `ha-dialog` are Home Assistant components, not stable APIs; the fallbacks (plain inputs, `window.confirm`) are tested in the fake dashboard, where they are absent.
- The status in the menu is stale or absent until the section is opened (D3).
- The server restarts the quirks on each save; two quick saves give two restarts. The form is disabled while a request runs.
- The generic form cannot express a rule between two options. None exists today. Such a quirk would add a validation on the server (shown as a field error) or a custom component (D5).
- A change in the descriptor contract (change 1, D7) breaks this front end; both are versioned together in 0.4.0 and the TypeScript types of `api.ts` are the check.
