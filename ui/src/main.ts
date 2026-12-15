import { registerUiPlugin } from "@vtherm/dashboard-sdk";
import "./section";
import { translations } from "./translations";

// Every contribution id of this plugin starts with `vtherm_quirks.`. The elements are defined by the imports above, before the plugin
// registers: the dashboard creates them when it shows a contribution.
registerUiPlugin({
  id: "vtherm_quirks",
  translations,
  contributions: {
    thermostat_config: [
      {
        id: "vtherm_quirks.tab.main",
        title: "tab.title",
        icon: "mdi:tune-vertical",
        component: "vtherm-quirks-section",
        placement: { after: "core_tpi.tab.main" },
        // The section draws its own actions: the draft of the thermostat is not ours.
        save_actions: "component",
        // A quirk needs a saved thermostat (`new` is the creation page) over a climate or a valve. No `status`: the status of the menu is
        // a pure function of its context, and the state of the quirks comes from the server.
        visible: ({ thermostatId, thermostatType }) => thermostatId !== undefined && thermostatId !== "" && thermostatId !== "new" && (thermostatType === "over_climate" || thermostatType === "over_valve"),
      },
    ],
  },
});