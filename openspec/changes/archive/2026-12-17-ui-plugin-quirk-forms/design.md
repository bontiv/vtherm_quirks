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
| `section.ts` | `vtherm-quirks-section`: reads, holds the state, shows cards, polls the status while connected, redraws on a change of `hass.language`. |
| `quirk-card.ts` | `vtherm-quirks-card`: one underlying (quirk summary, state, alerts, actions). |
| `quirk-form.ts` | `vtherm-quirks-form`: create and edit; entities and generic options. |
| `option-field.ts` | One descriptor to one `ha-selector` (built by hand when the mode is not `box`; fallback input) and its error text. |
| `confirm.ts` | The delete confirmation (a `ha-dialog` with a fallback). |
| `translations.ts` | Catalog (English, French, German). |

### D2. The contribution (DECISIONS)
```ts
{ id: "vtherm_quirks.tab.main", title: "tab.title", icon: "mdi:tune-vertical",
  component: "vtherm-quirks-section", placement: { after: "core_tpi.tab.main" },
  save_actions: "component",
  visible: ({ thermostatId, thermostatType }) =>
    thermostatId !== "" && thermostatId !== "new" &&
    (thermostatType === "over_climate" || thermostatType === "over_valve") }
```
- **Types (DECISION).** Visible for `over_climate` and `over_valve` only.
- **Not on the page of a new thermostat (DECISION).** The dashboard uses the identifier `new` for the thermostat that is being created (`NEW_THERMOSTAT` in `router.ts`, used by `panel.ts` for the creation page) and can give an undefined `thermostatId` to a contribution. A quirk needs a saved thermostat: there is nothing to attach it to before the first save, and a command with `new` would fail. So the section is hidden when `thermostatId` is empty or `new`. It appears as soon as the thermostat is saved and opened.
- **The type comes from the draft.** `thermostatType` of the visibility context is read from the draft of the thermostat, which can be unsaved (`panel.ts` builds it from the values being edited), while the server reads the type of the **saved** entry. A user who changes the type in the draft sees the section appear or disappear at once, and the server answers for the saved type: when the saved type has no compatible quirk, the section shows the message "no quirk fits this thermostat" (spec: Thermostat without compatible quirk). This is accepted; the section never writes the type.
- `save_actions: "component"` (DECISION), because the draft writes the VTherm configuration, not ours; the section draws its own buttons and never touches the draft (spec: "The thermostat draft is not touched").
- **No `status` function (DECISION, see D3).**
### D3. No status in the menu (DECISION)
The first draft had a status in the menu (off, complete, incomplete) read from a module-level cache that the section filled after each read. The documentation of the dashboard (`hooks-and-placement.md`) says that `status` is a **pure function of the context** that the visibility condition receives, called at each drawing of the menu. A cache is not pure, and nothing in the documentation says that the menu is drawn again when a module variable changes, so the status could stay stale or absent. The data the status needs (quirk entries of the integration) is not in the context (`values`, `hass.states` and the registries do not hold it), and the dashboard gives no way to ask the server from a status function. So the contribution declares **no `status`**, and the menu shows none. The state of each quirk (running, not configured, ignored, alerts) is shown inside the section, where it can be read from the server. A status can come back in a later version if the dashboard offers an asynchronous one.
### D4. Reading and refreshing
On connect (and when `thermostatId` or the language changes): `vtherm_quirks/thermostat` and `vtherm_quirks/describe` (all quirks compatible with the thermostat) with the language, and `vtherm_quirks/candidates` only when a create form opens (it runs the device discovery). `vtherm_quirks/status` every 10 seconds while connected and while `document.visibilityState` is visible, one request at a time; after a write, every 2 seconds up to 30 seconds or until the state of the written underlying is no longer `not_started`. A failed refresh keeps the last data and shows the "not up to date" notice. The timer is cleared in `disconnectedCallback`. Descriptors are cached per language in the element. **The language comes from `hass`**: the dashboard gives the property `language` only to its own overview, not to the sections of other plugins, so the section reads `hass.language` (the same value as `hass.locale.language`) and redraws and asks the server again when it changes. The element declares `hass` as a reactive property, so Lit redraws when the dashboard gives a new `hass`, and the section compares the language with the one it last asked for before it calls the server.

### D5. Generic form (DECISION: schema-driven; custom component later)
`option-field.ts` maps a descriptor to a `FieldDefinition` (`boolean`, `number` or `integer` when the step is an integer, `select`) and uses `selectorOf` for the selector; the label and the description come from the descriptor and are set on the `ha-selector` (`label`, `helper`), because `FieldDefinition` has neither. **The display mode is kept (DECISION).** `selectorOf` always builds a number selector in `box` mode, so the slider of `sonoff_trvzb` and `sonoff_trv_zbt` would become a text box. When the descriptor mode is `slider`, `option-field.ts` builds the selector object by hand (`{ number: { min, max, step, unit_of_measurement, mode: "slider" } }`) and gives it to `ha-selector`; for `box` it uses `selectorOf`. The same descriptor therefore gives the same control as the Home Assistant form of the config flow. The form holds a local draft object per quirk, compares it with the stored values to enable Save, and sends the whole options object (the server validates and fills defaults). `unsupported` fields are listed read-only, and their **stored value is sent back unchanged** in the options of an update (the update replaces the options and `resolve_options` fills the defaults of any missing key, so omitting the field would silently replace its stored value by the default). In a create, they take the default of the descriptor. Entity roles use an `entity` field with `domains` of the role; required roles block Save; the discovery prefill comes from `candidates`. A quirk change in the create form drops the previous quirk's entities and options. Later extension: if a descriptor carries `component` (change 1, D9), the form draws that element in place of the generic options. Not built now.

### D6. Saving
One command per user action: create, update (with the `revision` read), delete (with the `revision`). While the request runs the buttons are disabled. On `saved: false` the `errors` map is shown by field (`entities.<role>` for roles). On `stale_revision` or `already_configured` the section reads again and shows a notice; the form keeps the typed values in memory so the user can reapply them (the form is closed, not silently resubmitted). The notice "saving restarts the quirks of this thermostat and resets their counters" is the DECISION 2 made visible. The answer of a write is the new state, used at once; the status polling follows (D4).

### D7. Creating and deleting (DECISIONS)
Deleting the last quirk of a thermostat removes the quirk entry of that thermostat (change 1, D4): the UI says nothing about entries; the user sees "no quirk". It never removes the service entry "Dashboard integration", which the section cannot see or change. Creating the first quirk uses the `import` step on the server (change 1, D5): the UI sends the same `create`. The confirmation text for a delete says that the thermostat restarts its quirks and that the device keeps the last values written to it.

### D8. Translations (English required)
English is complete; French and German are complete for titles, actions, notices, states and errors (they are short; the test fails on a key that is not in English, and checks the fallback, as the sample does). Labels and descriptions of options, roles, choices and alerts come from the server in the language of `hass.language`, so they are not in this catalog. The element redraws on a language change by reading `hass.language` (D4), not a `language` property that the dashboard does not give to these sections.

### D9. Documentation
`docs/quirks/dashboard.md`: what the section does, the requirements (dashboard 0.4.0 or later, an administrator, and the service "Dashboard integration"), what the service is and why it exists (the first flow creates it, the next flows add the quirks of a thermostat; the section and the commands exist while it does), the repair that an updated installation sees and how to fix it, what happens if the service is deleted in Home Assistant (the section disappears at the next page load, the quirks keep running, the repair comes back), the restart and counters notice, what a delete leaves on a device, how to read alerts, and how a contributor adds an option to a quirk (it appears in the form with no front-end change, as long as it is a boolean, number or select). A line in each README quirk or features section.

### D10. Texts from the server are shown as text (DECISION)
Labels, descriptions, alert texts, thermostat names and entity ids reach the browser as strings and contain values the user controls (a thermostat can be named `<img src=x onerror=...>`). Every such value is drawn as text: Lit templates (`${value}`) or `textContent`. `unsafeHTML`, `innerHTML` and `insertAdjacentHTML` are not used anywhere in `ui/src`, and a test enforces it twice: a scan of the sources for those names, and a render of a card, a field and an alert whose texts hold `<img src=x onerror=...>` and a `<script>`, checking that the element holds no `img` or `script` child and that the text is shown literally.
## Open questions

None. Settled by the user: the first-entry limit of the first draft is gone (the service entry always exists, change 1 D12), the quirk cards are independent with one save per card, no status in the menu (D3), the description of an option is the helper text of its control (no help button), and a simple confirmation for a delete.

## Risks / Trade-offs

- The section depends on the service entry: if a user deletes it in Home Assistant, the section and the commands are gone until the repair (change 1) is fixed. The documentation says so.
- The section is hidden on the creation page of a thermostat and its visibility follows the unsaved type of the draft (D2); the server answers for the saved type.
- `ha-selector` and `ha-dialog` are Home Assistant components, not stable APIs; the fallbacks (plain inputs, `window.confirm`) are tested in the fake dashboard, where they are absent.
- The menu shows no status (D3), so a user sees the state of the quirks only by opening the section.
- The server restarts the quirks on each save; two quick saves give two restarts. The form is disabled while a request runs.
- The generic form cannot express a rule between two options. None exists today. Such a quirk would add a validation on the server (shown as a field error) or a custom component (D5).
- A change in the descriptor contract (change 1, D7) breaks this front end; both are versioned together in 0.4.0 and the TypeScript types of `api.ts` are the check.
