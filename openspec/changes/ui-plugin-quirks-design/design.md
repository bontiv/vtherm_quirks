# Design

## Context

The section is drawn by the Lit elements of `ui/src`:
- `section.ts` draws the whole section;
- `quirk-card.ts` draws one underlying;
- `quirk-form.ts` draws the edit form;
- `confirm.ts` draws the delete confirmation;
- `option-field.ts` draws one field.

Only `option-field.ts` uses a Home Assistant component (`ha-selector`), and it waits for it with `ensureHaControls()`. Everything else is plain HTML. The SDK's `HA_CONTROLS` already waits for `ha-button`, `ha-card`, `ha-alert` and `ha-dialog`. So once `ensureHaControls()` resolves, these components are defined too, or they never will be.

How the native tabs do it, read in `vtherm_dashboard/frontend/src`:
- `native-tab.ts`: `<ha-card .header=${title}><div class="card-content">`. The host has `padding: 16px`. The card has `max-width: 1240px`. `.card-content` has `padding: 0 16px 16px`. Fields have `margin-bottom: 12px`.
- `card-actions.ts`: the actions bar is `display: flex; justify-content: space-between; gap: 8px; padding: 8px 16px 16px; border-top: 1px solid var(--divider-color)`. The secondary action is `ha-button appearance="plain"`, and Save is `appearance="filled"`.
- `ha.ts` `renderDialog`: `ha-dialog .open header-title .heading @closed=cancel`. The buttons always have `slot="secondaryAction"` and `slot="primaryAction"`. With Home Assistant 2026 they go inside `ha-dialog-footer slot="footer"`, whose slots have those names. In older versions they go directly in the dialog. When `ha-dialog` is not defined, a dialog of the page is drawn instead.
- `ha.ts`: `<ha-alert alert-type=${type}>`.
- The native "Add an entity" button is `ha-button size="s" appearance="filled" variant="brand"`.

The menu groups are `CORE_MENU_GROUPS.settings = "core:settings"` and `features`. TPI and the valve regulation are both in `settings`. Because our entry has no group, it cuts that run in two, and the menu shows the heading twice.

## Goals / Non-Goals

**Goals:**
- The section matches the native tabs in both themes. It uses the same components and the same spacing.
- Each Home Assistant component keeps a plain fallback, which is what the fake dashboard of the tests sees.
- The existing tests keep working: each control keeps its class.

**Non-Goals:**
- Changing a websocket command, the data, or the behavior of the section (`ui-plugin-quirk-forms`).
- Showing a status in the menu. D3 of `ui-plugin-quirk-forms` stays.
- A custom form component for a quirk.
- Importing the internal helpers of the dashboard. `renderDialog` and `card-actions` are not part of the SDK, so we follow their pattern without reusing their code.

## Decisions

### D1. One `ha-card` drawn by the section
`section.ts` draws `<ha-card .header=${t("tab.title")}>` around everything it shows: loading, error, not eligible, notices, general alerts, and the underlyings. The styles are those of the native tab. The host has `padding: 16px`, the card has `max-width: 1240px`, and `.card-content` has `padding: 0 16px 16px`. The cards (`vtherm-quirks-card`) lose their own border. They become blocks split by `border-top: 1px solid var(--divider-color)`, with a title of the underlying in `font-weight: 500`.

Fallback: `<div class="card">` with `<h2>`, `background: var(--ha-card-background, var(--card-background-color))`, `border-radius: var(--ha-card-border-radius, 12px)` and `border: 1px solid var(--divider-color)`.

- Alternative rejected: one `ha-card` per underlying. A native tab is one card, and several stacked cards would not look like the other pages.

### D2. A shared module `ha.ts` in `ui/src`
A small module draws the Home Assistant controls with their fallback, so the same logic is not repeated in five files:
- `button(label, { className, appearance, variant, disabled, onClick })` gives `ha-button`, or a `<button>` styled with the theme variables.
- `alert(type, content)` gives `ha-alert alert-type`, or a `<div role="status|alert">` with a border colored by `--{type}-color`.
- `alertType(severity)` maps `error` and `critical` to `error`, `warning` to `warning`, and everything else to `info`.
- `cardStyles` holds the fallback CSS.

Each function checks `customElements.get(tag)` when it draws. The section waits for `ensureHaControls()`, as `option-field.ts` does, before its first draw of the controls, then draws again.

- Alternative rejected: copying `ha.ts` from the dashboard. It depends on internal modules (`isDefined`, its translations).

### D3. Buttons and their classes
Every `<button>` becomes `button(...)` and keeps its class (`add`, `edit`, `delete`, `save`, `cancel`, `confirm`, `retry`). The appearances are:

| Button | Appearance and variant |
|---|---|
| Add (main action of an empty underlying) | `appearance="filled"`, `variant="brand"`, `size="small"`, like the small buttons of the dashboard |
| Edit | `appearance="plain"` |
| Delete (card) | `appearance="plain"`, `variant="danger"` |
| Save | `appearance="filled"` |
| Cancel | `appearance="plain"` |
| Retry | `appearance="plain"` |
| Delete (dialog) | `appearance="filled"`, `variant="danger"` |

The focus goes back to `.delete` with `focus()` on the element. `ha-button` forwards it to its inner button.

### D4. The confirmation is a `ha-dialog`
`confirm.ts` follows the pattern of `renderDialog`:
- `ha-dialog .open=${true} header-title .heading`, with the text as the body.
- The buttons always take the slots `secondaryAction` and `primaryAction`. They go inside `ha-dialog-footer slot="footer"` when it is defined (Home Assistant 2026: the footer has these two slots, and a button without a slot is not shown), and directly in the dialog otherwise.
- `@closed` sends `cancel`. Escape and a click on the scrim close the dialog, so they cancel too. Only the Delete button sends `confirm`.

Cancel has the `autofocus` attribute: the dialog of Home Assistant 2026 (`wa-dialog`) moves the focus when it opens and gives it to that child. The element also focuses `.cancel` after `updateComplete` and the next frame, for the fallback and older dialogs. The focus waits for the `ha-button` to be drawn (`focusWhenDrawn`), because its `focus()` throws before its first rendering. When `ha-dialog` is not defined, the current inline panel stays as the fallback, with its `role="alertdialog"` and its Escape handling. The card keeps the dialog in its own shadow root, so the closing focus still goes back to its `.delete`.

- Alternative rejected: `window.confirm`. It cannot be themed or translated in its buttons, and it blocks the page.

### D5. Form layout
The form block draws the title of the underlying (as it already does), then the form. Fields get `margin-bottom: 12px`, which is what the native `.fields > *` uses. A helper text keeps its own margin in the field. The headings Entities and Options become `<h3>`, styled like a native subheading (`font-size: var(--ha-font-size-l, 16px)`, `font-weight: 500`, `margin: 16px 0 8px`). The restart notice is `alert("info", …)`. The actions bar copies `card-actions` with Cancel on the left and Save on the right. Its padding is reduced to `8px 0 0`, because the bar is inside the block and not at the bottom of the card.

### D6. Menu entry
`main.ts` adds `group: CORE_MENU_GROUPS.settings` and removes `icon`. Placement stays `{ after: "core_tpi.tab.main" }`. The test of the plugin checks the group and that there is no icon. The test of the fake dashboard checks that TPI, Quirks and the valve regulation are in one run of one group.

### D7. Values of the summary
A pure function `displayValue(option: OptionDescriptor | undefined, value: unknown)`:
- `select`: the label of the choice whose `value` matches, or the stored value.
- `boolean`: `t("value.yes")` or `t("value.no")`.
- `number`: `String(value)` followed by `" " + unit` when the unit is not null.
- `unsupported`, or no descriptor: `String(value)`.

The new keys `value.yes` and `value.no` go in English, French and German ("Yes/No", "Oui/Non", "Ja/Nein"). The result is drawn as text (D10 of `ui-plugin-quirk-forms`).

### D8. No color literal
The styles use only `var(--…)`: `--primary-text-color`, `--secondary-text-color`, `--divider-color`, `--error-color`, `--warning-color`, `--info-color`, `--ha-card-background`, `--card-background-color`, `--ha-card-border-radius`. A test reads `ui/src/*.ts` and fails on `#[0-9a-f]{3,8}\b`, `rgb(`, `rgba(`, `hsl(` or a CSS named color in a `css` block.

## Risks / Trade-offs

- [The API of `ha-button` and `ha-dialog` changes between Home Assistant versions (`appearance` and `variant` since 2025.10, `ha-dialog-footer` in 2026)] → We follow what vtherm_dashboard 0.4.0 does, because it targets the same versions. The fallbacks cover an element that is not defined. The manual test is done on HA 2026.11.
- [`variant="danger"` does not exist on an older `ha-button`] → An unknown attribute is ignored and the button stays a plain button. The text is still "Delete" and the dialog still asks.
- [The fake dashboard has no Home Assistant component, so the vitest tests only see the fallbacks] → Each helper of `ha.ts` gets a unit test where the tag is defined by a stub element. The rendering with the real components is checked by hand in Home Assistant (task 6).
- [The focus inside `ha-dialog` depends on its own focus trap] → The focus is set after `updateComplete` and the next frame. If the dialog moves the focus first, the test by hand will show it.

## Migration Plan

No migration is needed. The bundle is rebuilt and released with 0.4.0 in PR #23. The look changes, but no stored data or setting does. To roll back, revert the commits of this change on `feat/11-ui-plugin`.

The capability `dashboard-quirks-appearance` is new and only adds requirements, so the order of archiving with `ui-plugin-quirk-forms` does not matter.
