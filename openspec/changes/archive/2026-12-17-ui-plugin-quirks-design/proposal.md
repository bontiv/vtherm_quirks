# Proposal

## Why

A manual test of the Quirks section in vtherm_dashboard 0.4.0 found that it works, but it does not look like the native tabs. The rules of the dashboard (`docs/plugins/theming.md`) say to use the components of Home Assistant. The section breaks them in these ways:
- Its buttons are plain HTML buttons.
- It has no `ha-card` and no title.
- Its notices and alerts are plain text.
- Its delete confirmation is a panel inside the card, not a `ha-dialog`.
- Its menu entry splits the "General settings" group. This shows a second heading.
- Its icon is the only one in that menu.
- The summary of a quirk shows raw values (`false`, `local`).

These problems come from PR #23, which is not merged yet. We fix them in the same PR so that 0.4.0 ships with a section that matches the dashboard.

## What Changes

- The section is drawn in a `ha-card`. The card's title is the section's title, like the native tabs. Each underlying is a block inside that card, split from the next by a divider.
- Every action is a `ha-button`: Add, Edit, Delete, Save, Cancel, Retry, and the buttons of the confirmation. The main action is filled and the others are plain. When `ha-button` is not defined, a plain button styled with the dashboard variables is drawn instead.
- The restart notice, the read and write errors, the stale notice and the alerts are drawn as `ha-alert`. The type of each alert comes from the severity sent by the server.
- The delete confirmation is a `ha-dialog`. When `ha-dialog` is not defined, the inline panel stays as a fallback. The focus rules stay the same: the focus goes to Cancel, and back to Delete when the dialog closes.
- The edit form keeps the frame of its underlying. Its fields have the same spacing as the native fields. Its actions sit in a bar at the bottom, like the native actions.
- The menu entry joins `CORE_MENU_GROUPS.settings`, so it has no heading of its own. It has no icon anymore.
- The read-only summary shows readable values:
  - the label of the choice for a select;
  - a translated Yes or No for a boolean;
  - the value with its unit for a number;
  - the raw value for an unsupported field.

No behavior, command or data changes. Only the look of the section and the text of the values change.

## Capabilities

### New Capabilities
- `dashboard-quirks-appearance`: how the Quirks section looks in the vtherm dashboard:
  - the Home Assistant components it uses, and their fallbacks;
  - its card, menu entry and confirmation dialog;
  - how values are shown in the read-only summary.

### Modified Capabilities
None. The section's capabilities (`dashboard-quirks-section`, `dashboard-quirk-editing`, `dashboard-quirk-alerts`) belong to the change `ui-plugin-quirk-forms`, which is not archived yet. This change only adds requirements and does not change theirs.

## Impact

- `ui/src/main.ts`: the menu group, and no icon.
- `ui/src/section.ts`, `quirk-card.ts`, `quirk-form.ts`, `confirm.ts`, `option-field.ts`: the components of Home Assistant, the card, the spacing and the dialog.
- `ui/src/translations.ts`: the keys for Yes and No in English, French and German.
- `ui/test/*.test.ts`: tests for the new structure. The controls keep their classes (`.add`, `.edit`, `.delete`, `.save`, `.cancel`, `.confirm`, `.retry`), so the existing tests can keep finding them.
- Python, websocket commands and the release archive: no change. The UI bundle is rebuilt by the existing CI job.
- PR #23 on `feat/11-ui-plugin`: this change lands there, before the merge.
