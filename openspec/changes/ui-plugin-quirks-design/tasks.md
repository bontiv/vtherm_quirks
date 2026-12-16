# Tasks

Read `design.md` first. This change lands on `feat/11-ui-plugin` (PR #23), after `ui-plugin-quirk-forms`.

The tests are vitest with `@vtherm/dashboard-sdk/testing`. Run `npm test` in `ui/` (inside the dev container).

The fake dashboard defines no Home Assistant component, so every test sees the fallbacks unless it defines a stub element for a tag.

## 1. Home Assistant controls with fallbacks

- [x] 1.1 Write `src/ha.ts` (D2) with `button`, `alert`, `alertType` and the fallback styles.
  - Verify in `test/ha.test.ts`:
    - With a stub `ha-button`, `button` draws `ha-button` with the given `appearance`, `variant`, class and disabled state, and a click calls the handler.
    - Without the stub, `button` draws a `<button>` with the same text and class.
    - `alertType` maps `error` and `critical` to `error`, `warning` to `warning`, and `info` and an unknown severity to `info`.
    - `alert` draws `ha-alert alert-type`, or a fallback block that has the text and a role.
- [x] 1.2 Add the scan of color literals (D8) to the source scan of `test/section.test.ts`. Remove any literal it finds in `ui/src`.
  - Verify: the test fails on a `#fff` added for a try, and passes on the sources.

## 2. Section card and menu entry

- [x] 2.1 In `main.ts`, add `group: CORE_MENU_GROUPS.settings` and remove `icon` (D6).
  - Verify in `test/plugin.test.ts`:
    - The contribution has the core settings group and no icon.
    - In the fake dashboard, `core_tpi.tab.main`, `vtherm_quirks.tab.main` and the regulation by valve are one run of the same group.
    - The placement test still passes.
- [x] 2.2 In `section.ts`, draw the `ha-card` with the translated title around every state (loading, error, not eligible, ready), with the fallback card (D1). The retry action becomes `button`, and the error, stale and result notices become `alert`.
  - Verify in `test/section.test.ts`:
    - There is one card with the title for two underlyings.
    - There is one card for loading and one for the error.
    - The retry button is still found by `.retry` and reads again.
    - The error is a block with `role="alert"`.
    - The fallback card is drawn without a stub, and `ha-card` is drawn with a stub.
- [x] 2.3 In `quirk-card.ts`, remove the border of the card, draw the block split by a divider with the title of the underlying, and use `button` for Add, Edit and Delete with the appearances of D3. Draw the alerts with `alert(alertType(severity), …)` and keep the severity as text.
  - Verify:
    - The existing card tests pass with `.add`, `.edit` and `.delete`.
    - With stubs, Add is filled with variant brand, Edit is plain, and Delete is plain with variant danger.
    - A `warning` alert gives `alert-type="warning"` with its title, description and severity label.
    - The hostile-text test still finds no `img` or `script`.

## 3. Form layout and summary values

- [x] 3.1 In `quirk-form.ts` and `option-field.ts`, apply the layout of D5:
  - fields get `margin-bottom: 12px`;
  - the Entities and Options headings become `h3`;
  - the restart notice is `alert("info", …)` above the actions;
  - the write message is `alert("error", …)`;
  - the actions bar has Cancel then Save (Save filled, Cancel plain).
  - Verify in `test/editing.test.ts`:
    - The notice comes before the actions bar.
    - Cancel comes before Save in the bar.
    - Save is filled with a stub.
    - Save and Cancel are still found by `.save` and `.cancel`, and every editing test passes.
- [x] 3.2 Write `displayValue` (D7). Use it in the summary of `quirk-card.ts`, and add `value.yes` and `value.no` in English, French and German.
  - Verify in `test/section.test.ts`:
    - A select shows the label of its choice.
    - A boolean shows "No" in English and "Non" in French.
    - A number with a unit shows "10 %".
    - An option without a descriptor shows its key and its stored value.
    - The translation checks for `fr` and `de` still pass.

## 4. Delete confirmation dialog

- [x] 4.1 Rewrite `confirm.ts` with `ha-dialog` (D4):
  - title and text as now;
  - Cancel plain and Delete filled with variant danger;
  - the buttons take the slots `secondaryAction` / `primaryAction`, inside `ha-dialog-footer` when it is defined;
  - `@closed` sends `cancel`, and the focus goes to `.cancel` (with `autofocus`) after the dialog opens;
  - the inline panel stays as the fallback.
  - Verify in `test/editing.test.ts`:
    - With a stub `ha-dialog`, the dialog is drawn with the name of the quirk and of the underlying, and a `closed` event sends no command and gives the focus back to `.delete`.
    - Without a stub, the existing tests pass: confirmed sends one delete, cancelled sends nothing, deleting the last quirk shows the empty state, and the focus goes in and comes back.

## 5. Checks

- [x] 5.1 Run `npm run typecheck`, `npm test` and `npm run build` in `ui/`, and `.devcontainer/run-tests.sh vtherm_quirks`.
  - Verify: all green, and the UI test count is higher than the 57 tests of before.
- [x] 5.2 Build the release archive with `scripts/package_release.sh` and check it with `scripts/check_release_archive.py`.
  - Verify: "the archive is good".

## 6. Manual check in Home Assistant

- [x] 6.1 Install the bundle in the Home Assistant of the dev container (HA 2026.11, vtherm_dashboard 0.4.0) and open the Quirks section of an over_climate thermostat in the light theme and the dark theme. Check:
  - one card with the title "Quirks";
  - Home Assistant buttons;
  - the general settings heading appears once in the menu, and Quirks has no icon;
  - the form with spaced fields, the info notice and the actions bar;
  - the delete dialog: Escape cancels and the focus comes back;
  - readable values in the summary;
  - an `entity_disabled` alert drawn as a warning.
  - Verify by the list of these checks ticked in PR #23. `gh` cannot attach images to a pull request: screenshots of each theme are added by hand if wanted.

## Workflow follow-up

- Archive `ui-plugin-backend-api`, `ui-plugin-skeleton-ci`, `ui-plugin-quirk-forms`, then this change, before or with the 0.4.0 release.
