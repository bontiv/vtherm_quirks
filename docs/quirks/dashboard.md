# Configure the quirks from the dashboard

The section **Quirks** of the thermostat configuration in vtherm_dashboard lists the quirks of a thermostat and lets you add, change and delete them, without the Home Assistant configuration flow. The server applies the same checks as the flow.

## Requirements

- vtherm_dashboard 0.4.0 or later, and a Home Assistant user who is an administrator.
- The service **Dashboard integration** of this integration (below).
- A saved thermostat of type `over_climate` or `over_valve`. The section is hidden on the page of a thermostat that is being created, and for an `over_switch` thermostat. It follows the type that is in the draft; the server answers for the saved type, and the section says when no quirk fits it.

If the dashboard is installed after Home Assistant started, reload the integration or restart Home Assistant. A checkout of the sources has no section until the UI module is built (see `CONTRIBUTING.md`); the release archive has it.

## The service "Dashboard integration"

The first time you add the integration, it creates one entry named **Dashboard integration**. It holds no quirk. It makes sure that the integration is always set up, so that the commands and the section exist even before the first quirk. Add the integration again to create the quirks of a thermostat in the Home Assistant flow, as before (one entry per thermostat).

- **Updated installation.** If you already have quirk entries and no service, a repair "Dashboard integration service missing" appears. Fix it to create the service. Your quirks are not changed and keep running meanwhile. The same repair appears when the service is disabled or failed, and the fix enables or reloads it.
- **Deleting the service.** If you delete it in Home Assistant, the section disappears at the next page load and the commands answer an error. The quirks keep running, and the repair comes back. The dashboard never deletes the service: deleting the last quirk of a thermostat removes only the entry of that thermostat.

## Use

One card per underlying entity of the thermostat shows its quirk, its state and its alerts, or **Add a quirk** (with the quirk detected from the device, if any).

- **Add or edit.** Choose the quirk (the detected one is preselected), check the entities (prefilled from the device) and set the options. The options are drawn from the quirk itself: a switch, a number (slider or box, with its bounds and unit) or a list. The server checks the values and the form shows each error under its field.
- **Saving restarts the quirks of the thermostat** and resets their counters. Two quick saves give two restarts.
- **Delete.** A confirmation names the quirk and the underlying. Deleting restarts the quirks of the thermostat; the device keeps the last values that the quirk wrote to it (a valve opening, a TRV mode). Each quirk page says what it leaves.
- **Changed elsewhere.** If the configuration was changed in another tab or in the Home Assistant flow, the section reads it again and tells you; check it and save again.

## State and alerts

The state is one of: **Running**, **Not started** (the thermostat has not started it yet, right after a save), **Not configured** (a required entity is missing) or **Ignored** (the quirk is unknown or not compatible with the thermostat). The alerts are the repairs that the quirk reports (a disabled entity, a setting of the thermostat that prevents the quirk from working), with their text in your language. The section reads the state every 10 seconds while it is open, and every 2 seconds for 30 seconds after a save. If a read fails, the last data stays with a notice "Not up to date".

## For contributors

An option added to `options_schema()` of a quirk appears in the form with no front-end change, as long as it is a boolean, number or select selector. A text in `translations/*.json` (`config.step.options.data` and `data_description`, `config.step.entities`, `selector.<key>.options`) gives its label, description and choices. Another selector is shown as read-only ("cannot be edited here") and its stored value is kept; a test fails until it is supported.
