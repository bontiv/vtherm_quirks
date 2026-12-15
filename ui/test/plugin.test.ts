// @vitest-environment happy-dom
import type { UiPluginDefinition } from "@vtherm/dashboard-sdk";
import { assertCompleteTranslations, createFakeHost, findTranslationProblems } from "@vtherm/dashboard-sdk/testing";
import type { FakeHost } from "@vtherm/dashboard-sdk/testing";
import { beforeAll, describe, expect, it } from "vitest";

let host: FakeHost;
let plugin: UiPluginDefinition;

const nativePlugin = (id: string): UiPluginDefinition => ({
  id,
  translations: { english: {}, catalogs: {}, t: (key: string) => key, language: "en", setLanguage: async () => undefined, resolve: (_language: string, key: string) => key, warnings: [] } as never,
  contributions: { thermostat_config: [{ id: `${id}.tab.main`, title: "title", component: "native-tab" }] },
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

beforeAll(async () => {
  host = createFakeHost({ dashboardVersion: "0.4.0" });
  host.registerPlugin({ id: "core", translations: { english: {} } as never, contributions: {} });
  host.registerPlugin(nativePlugin("core_tpi"), { requires: ["core"] });
  plugin = await load();
  // The relations are the ones that the Python side declares.
  host.registerPlugin(plugin, { requires: ["core"], load_after: ["core_tpi"] });
});

describe("the vtherm_quirks plugin", () => {
  it("registers without problem", () => {
    expect(host.issues()).toEqual([]);
  });

  it("has the identifier of the Python declaration", () => {
    expect(plugin.id).toBe("vtherm_quirks");
  });

  it("starts every contribution identifier with vtherm_quirks.", () => {
    for (const entries of Object.values(plugin.contributions ?? {})) {
      for (const entry of entries as readonly { id: string }[]) {
        expect(entry.id.startsWith("vtherm_quirks.")).toBe(true);
      }
    }
  });

  it("adds no contribution to the configuration of a thermostat yet", () => {
    const ids = host.resolved("thermostat_config").map((entry) => entry.id);
    expect(ids.filter((id) => id.startsWith("vtherm_quirks."))).toEqual([]);
    expect(ids).toContain("core_tpi.tab.main");
  });

  it("has an English catalog and complete French and German catalogs", async () => {
    expect(plugin.translations.english["plugin.title"]).toBeTruthy();
    await assertCompleteTranslations(plugin.translations, ["fr", "de"]);
    expect(await findTranslationProblems(plugin.translations, ["fr", "de"])).toEqual([]);
  });
});