# Proposal

## Why

Issue #11: quirks have no UI configuration. With the server API (change 1) and the module chain (change 2) in place, the screens can be built: an administrator opens a thermostat in vtherm_dashboard, sees the quirks of its underlyings, and creates, changes or deletes them without leaving the dashboard.

This is change 3 of 3. Order: `ui-plugin-backend-api`, then `ui-plugin-skeleton-ci`, then `ui-plugin-quirk-forms` (this one). It needs both: the commands `vtherm_quirks/...` and the service entry of change 1, and the module `vtherm_quirks` that registers (change 2). Because the service entry always exists, the section is available even before the first quirk.

## What Changes

- A section "Quirks" in the configuration menu of saved `over_climate` and `over_valve` thermostats (hidden on the creation page), placed after the TPI section. It declares no menu status (the status of the dashboard is a pure function of its context).
- In the section: one card per underlying of the thermostat, with its quirk (detected, configured, running, alerts) or an "Add a quirk" action.
- Create: choice of the quirk (the detected one preselected), the entities of its roles (prefilled by the discovery), the options.
- Edit: the same form with the stored values. Delete: with a confirmation that says what happens to the running quirk.
- One generic form drawn from the option descriptors of the server (boolean, number with bounds, select), validated by the server, with the field errors shown under each field.
- Alerts of the running quirks (the repairs of the integration) shown in the section, refreshed while it is visible.
- Translations: English, with French and German. Documentation in `docs/quirks/` and a line in the three READMEs.
- Tests with the fake dashboard and the fake `hass` of the SDK.

Not in this change: a custom component for one quirk (the form allows it later), changes to the Python side beyond what changes 1 and 2 did, any change to a quirk.

## Capabilities

### New Capabilities
- `dashboard-quirks-section`: where the section appears, for which thermostats, its title, its status and the list of quirks it shows.
- `dashboard-quirk-editing`: creating, changing and deleting a quirk from the section, with the generic form, the saving rules and the errors.
- `dashboard-quirk-alerts`: the state and the alerts of the quirks shown in the section, and how they are refreshed.

### Modified Capabilities

## Impact

- New in `ui/src/`: the section, the quirk card, the generic form, the typed client of the commands, the translations. New in `ui/test/`: about 40 tests.
- `ui/src/main.ts`: adds the contribution.
- New `docs/quirks/dashboard.md` (including the service "Dashboard integration" and its repair); one line in `README.md`, `README.fr.md`, `README.de.md`; lines in `CHANGELOG.md`.
- No Python change, no new dependency (Lit and the SDK are already in `ui/`).
- Estimated size: about 950 lines of TypeScript, about 800 lines of tests (about 40), about 120 lines of documentation and translations.
