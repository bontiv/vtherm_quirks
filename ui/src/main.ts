import { registerUiPlugin } from "@vtherm/dashboard-sdk";
import { translations } from "./translations";

// Every contribution id of this plugin starts with `vtherm_quirks.`. This version registers the plugin and adds no contribution yet.
registerUiPlugin({
  id: "vtherm_quirks",
  translations,
  contributions: {},
});