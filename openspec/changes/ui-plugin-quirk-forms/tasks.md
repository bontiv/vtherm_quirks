# Tasks

Read `design.md` first. This is change 3 of 3. It needs the commands of `ui-plugin-backend-api` and the module chain of `ui-plugin-skeleton-ci`. All tests are vitest with `@vtherm/dashboard-sdk/testing` (`createFakeHost`, `createFakeHass`, `setWebSocketHandler`); run `npm test` in `ui/`.

## 1. Client and types

- [x] 1.1 Write `src/api.ts`: the types of the answers (thermostat, candidates, descriptors, status, write results) and one function per command, with the error codes as a union. Verify in `test/api.test.ts`: each function sends the right `type` and fields, a `saved: false` result keeps the `errors` map, an error frame gives its code.

## 2. Contribution and section

- [x] 2.1 Add the contribution and the translations (`tab.title` and the first keys) to `main.ts` and `translations.ts`. Verify in `test/plugin.test.ts`: the section is right after `core_tpi.tab.main`; visible for `over_climate` and `over_valve` and not for `over_switch`; hidden when `thermostatId` is `new`, empty or undefined even for `over_climate` (an unsaved draft type); `save_actions` is `component`; the contribution has no `status`; every id starts with `vtherm_quirks.`.
- [x] 2.2 Check that the contribution declares no `status` (design D3) and that the state of each quirk is shown in the card (task 2.4). Verify: a test reads the resolved contribution and finds no `status`.
- [x] 2.3 Write `section.ts` (read, loading, error with retry, not eligible, unauthorized, cards). Verify: loading then list, failed read shows the error and no list, `unauthorized` message, two underlyings give two cards.
- [x] 2.4 Write `quirk-card.ts` (summary of quirk, entities and options as read-only text, state, alerts, actions). Verify: configured card and empty card with the detected quirk.

## 3. Generic form

- [x] 3.1 Write `option-field.ts`. Verify: one test per descriptor type (boolean, number with bounds and unit, select with labels); a `slider` number gives a `ha-selector` with the selector built by hand (mode `slider`, bounds, step, unit) and a `box` number uses `selectorOf`; an `unsupported` field is read-only and its stored value is sent back in an update, a field error is linked to its control (`aria-describedby`).
- [x] 3.2 Write `quirk-form.ts` for create: quirk choice with the detected one selected, prefilled entities, required roles block Save, a change of quirk replaces roles and options. Verify with the descriptors of two real quirks copied from the server tests as fixtures.
- [x] 3.3 Add edit: stored values, Save disabled without a change, one update command with the revision, Cancel sends nothing. Verify.
- [x] 3.4 Add the server errors: field errors under the fields, `stale_revision` and `already_configured` read again with a notice, a connection failure keeps the form and the typed values. Verify with one test each.
- [x] 3.5 Add the restart notice and the check that the draft is untouched. Verify: the notice is shown next to Save; a fake draft receives no call and no `proposeChanges`.

## 4. Delete

- [x] 4.1 Write `confirm.ts` and the delete action: nothing is sent before the confirmation, the text names the quirk and the underlying and says what happens, focus goes in and returns. Verify: confirmed sends one delete with the revision, cancelled sends nothing, deleting the last quirk shows the empty state.

## 5. Alerts and refresh

- [x] 5.1 Add the state and the alerts to the card (text and severity, not color alone), and the alerts without underlying at the top. Verify: running, not started, ignored, an `entity_disabled` alert, no alert area without alerts.
- [x] 5.2 Add the polling (10 seconds, one request at a time, stopped on disconnect and when the page is hidden; fast polling after a write up to 30 seconds). Verify with fake timers: interval, stop on removal, one failed refresh keeps the last data with the notice, a new refresh clears it.
- [x] 5.3 Read the language from `hass.language` (not a `language` property) and ask the server again when a new `hass` carries another language. Verify with the fake host (`hass.setLanguage`): labels change from the English fixture to the French one, no request is sent when `hass` changes but the language does not, and the section works when no `language` property is given.
- [x] 5.4 Show server and user texts as text only. Verify: a test scans `ui/src` for `unsafeHTML`, `innerHTML` and `insertAdjacentHTML` and finds none; a test renders a card, a field and an alert with a thermostat name and an alert text `<img src=x onerror=alert(1)>` and a `<script>` and finds no `img` or `script` child and the text shown literally.

## 6. Texts, documentation, release

- [x] 6.1 Complete the English, French and German catalogs. Verify: `assertCompleteTranslations` and `findTranslationProblems` for `fr` and `de` pass.
- [x] 6.2 Write `docs/quirks/dashboard.md` (the service "Dashboard integration", the first flow and the next flows, the repair of an updated installation, deleting the service, the restart notice, what a delete leaves on a device, alerts, adding an option to a quirk) and add one line to the three READMEs. Verify by reading the page against the three specs of this change and against the `dashboard-service-entry` spec of change 1.
- [x] 6.3 Add the `### Added` line to `## [Unreleased]` of `CHANGELOG.md`. Verify: `python scripts/extract_changelog_notes.py` still passes.
- [ ] 6.4 Install a release-like archive in a Home Assistant with vtherm_dashboard 0.4.0 and try: a fresh install (first flow creates the service, the section exists with no quirk), an update with quirk entries (the repair appears, fixing it brings the section), create (detected and not), edit an option, see an alert, delete, change language, thermostat over a switch has no section. Verify by the list of those steps checked in the pull request.
- [x] 6.5 Run `npm run typecheck`, `npm test`, `npm run build` and the archive check of change 2. Verify: all green, about 40 tests for this change.
