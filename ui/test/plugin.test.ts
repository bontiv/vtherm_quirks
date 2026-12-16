// @vitest-environment happy-dom
import { CORE_MENU_GROUPS, groupMenu } from "@vtherm/dashboard-sdk";
import type { UiPluginDefinition } from "@vtherm/dashboard-sdk";
import { assertCompleteTranslations, createFakeHost, findTranslationProblems } from "@vtherm/dashboard-sdk/testing";
import type { FakeHost } from "@vtherm/dashboard-sdk/testing";
import { beforeAll, describe, expect, it } from "vitest";

let host: FakeHost;
let plugin: UiPluginDefinition;

// The native sections of the general settings, in their order: TPI, then the regulation by valve.
const nativePlugin = (id: string): UiPluginDefinition => ({
  id,
  translations: { english: {}, catalogs: {}, t: (key: string) => key, language: "en", setLanguage: async () => undefined, resolve: (_language: string, key: string) => key, warnings: [] } as never,
  contributions: { thermostat_config: [{ id: `${id}.tab.main`, title: "title", component: "native-tab", group: CORE_MENU_GROUPS.settings }] },
});

/** Import the module and give back the definition that it registers. */
async function load(): Promise<UiPluginDefinition> {
  let captured: UiPluginDefinition | undefined;
  (globalThis as { VThermUiPluginRegistry?: unknown }).VThermUiPluginRegistry = { dashboardVersion: "0.4.0", register: (definition: UiPluginDefinition) => (captured = definition) };
  try {
    await import("../src/main");
  } finally {
    delete (globalThis as { VThermUiPluginRegistry?: unknown }).VThermUiPluginRegistry;
  }
  return captured as UiPluginDefinition;
}

const context = (thermostatId: string | undefined, thermostatType: string) => ({ hass: host.hass, thermostatId, thermostatType, values: {}, centralValues: {} }) as never;

beforeAll(async () => {
  host = createFakeHost({ dashboardVersion: "0.4.0" });
  host.registerPlugin({ id: "core", translations: { english: {} } as never, contributions: {} });
  host.registerPlugin(nativePlugin("core_tpi"), { requires: ["core"] });
  host.registerPlugin(nativePlugin("core_valve_regulation"), { requires: ["core"], load_after: ["core_tpi"] });
  plugin = await load();
  // The relations are the ones that the Python side declares.
  host.registerPlugin(plugin, { requires: ["core"], load_after: ["core_tpi"] });
});

const section = () => host.resolved("thermostat_config").find((entry) => entry.id === "vtherm_quirks.tab.main")!;

describe("the vtherm_quirks plugin", () => {
  it("registers without problem, with the identifier of the Python declaration", () => {
    expect(host.issues()).toEqual([]);
    expect(plugin.id).toBe("vtherm_quirks");
  });

  it("starts every contribution identifier with vtherm_quirks.", () => {
    for (const entries of Object.values(plugin.contributions ?? {})) {
      for (const entry of entries as readonly { id: string }[]) {
        expect(entry.id.startsWith("vtherm_quirks.")).toBe(true);
      }
    }
  });

  it("puts the section right after the TPI section", () => {
    const ids = host.resolved("thermostat_config").map((entry) => entry.id);
    expect(ids.indexOf("vtherm_quirks.tab.main")).toBe(ids.indexOf("core_tpi.tab.main") + 1);
  });

  it("joins the general settings between TPI and the regulation by valve, with no heading of its own", () => {
    const entries = host.resolved("thermostat_config");
    const ids = entries.map((entry) => entry.id);
    const start = ids.indexOf("core_tpi.tab.main");
    expect(ids.slice(start, start + 3)).toEqual(["core_tpi.tab.main", "vtherm_quirks.tab.main", "core_valve_regulation.tab.main"]);
    // The menu shows one heading per run of one group: the three sections are in the same run.
    const run = groupMenu(entries).find((section) => section.entries.some((entry) => entry.id === "vtherm_quirks.tab.main"));
    expect(run?.group).toBe(CORE_MENU_GROUPS.settings);
    expect(run?.entries.map((entry) => entry.id)).toEqual(["core_tpi.tab.main", "vtherm_quirks.tab.main", "core_valve_regulation.tab.main"]);
  });

  it("has the core settings group and no icon", () => {
    const contribution = (plugin.contributions?.thermostat_config ?? [])[0] as unknown as { group?: string; icon?: string };
    expect(contribution.group).toBe(CORE_MENU_GROUPS.settings);
    expect(contribution.icon).toBeUndefined();
  });

  it("draws its own save actions and declares no status", () => {
    const contribution = (plugin.contributions?.thermostat_config ?? [])[0] as unknown as { save_actions?: string; status?: unknown };
    expect(contribution.save_actions).toBe("component");
    expect(contribution.status).toBeUndefined();
  });

  it.each(["over_climate", "over_valve"])("is visible for a saved %s thermostat", (type) => {
    expect(host.visible([section()], context("entry_salon", type))).toHaveLength(1);
  });

  it("is hidden for an over_switch thermostat", () => {
    expect(host.visible([section()], context("entry_salon", "over_switch"))).toHaveLength(0);
  });

  it.each(["new", "", undefined])("is hidden when the thermostat id is %j, even for an over_climate draft", (id) => {
    expect(host.visible([section()], context(id, "over_climate"))).toHaveLength(0);
  });

  it("has an English catalog and complete French and German catalogs", async () => {
    expect(plugin.translations.english["tab.title"]).toBeTruthy();
    await assertCompleteTranslations(plugin.translations, ["fr", "de"]);
    expect(await findTranslationProblems(plugin.translations, ["fr", "de"])).toEqual([]);
  });
});
