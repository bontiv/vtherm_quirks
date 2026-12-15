// @vitest-environment happy-dom
import { createFakeHass } from "@vtherm/dashboard-sdk/testing";
import type { FakeHass } from "@vtherm/dashboard-sdk/testing";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import "../src/section";
import type { QuirksSection } from "../src/section";
import { FakeServer, ZBT_INFO, find, findAll, settle, textOf } from "./server";

let hass: FakeHass;
let server: FakeServer;
let section: QuirksSection;

async function mount(props: Record<string, unknown> = {}): Promise<QuirksSection> {
  section = document.createElement("vtherm-quirks-section") as QuirksSection;
  Object.assign(section, { hass, thermostatId: "entry_salon", ...props });
  document.body.append(section);
  await settle(section);
  return section;
}

beforeEach(() => {
  hass = createFakeHass({ language: "en" });
  server = new FakeServer(hass);
});

afterEach(() => {
  vi.useRealTimers();
  document.body.replaceChildren();
});

describe("reading", () => {
  it("shows a loading text, then one card per underlying", async () => {
    section = document.createElement("vtherm-quirks-section") as QuirksSection;
    Object.assign(section, { hass, thermostatId: "entry_salon" });
    document.body.append(section);
    await section.updateComplete;
    expect(textOf(section)).toContain("Loading the quirks");
    await settle(section);
    expect(findAll(section, "vtherm-quirks-card")).toHaveLength(2);
    expect(textOf(section)).toContain("Sonoff TRV-ZBT");
    expect(textOf(section)).toContain("Add a quirk");
  });

  it("asks the descriptors in the language of hass and the thermostat by its id", async () => {
    await mount();
    expect(server.last("thermostat")).toMatchObject({ vtherm_id: "entry_salon" });
    expect(server.last("describe")).toMatchObject({ vtherm_id: "entry_salon", language: "en" });
  });

  it("shows the error and a retry action, and no list, when the read fails", async () => {
    server.failAll = "boom";
    await mount();
    expect(findAll(section, "vtherm-quirks-card")).toHaveLength(0);
    expect(textOf(section)).toContain("cannot be read (boom)");
    server.failAll = undefined;
    find(section, ".retry")?.click();
    await settle(section);
    expect(findAll(section, "vtherm-quirks-card")).toHaveLength(2);
  });

  it("says that an administrator is needed", async () => {
    server.failAll = "unauthorized";
    await mount();
    expect(textOf(section)).toContain("administrator is needed");
    expect(find(section, ".retry")).toBeUndefined();
  });

  it("says that no quirk fits a thermostat that is not eligible, with no add action", async () => {
    server.thermostat = { ...server.thermostat, eligible: false };
    await mount();
    expect(textOf(section)).toContain("No quirk fits this thermostat");
    expect(find(section, ".add")).toBeUndefined();
  });

  it("does nothing without a thermostat id", async () => {
    await mount({ thermostatId: "" });
    expect(server.calls).toHaveLength(0);
  });
});

describe("state and alerts", () => {
  it("shows the state of a quirk in words", async () => {
    await mount();
    expect(textOf(section)).toContain("State: Running");
    server.states = { "climate.one": "not_configured" };
    await section.refresh();
    await settle(section);
    expect(textOf(section)).toContain("a required entity is missing");
    server.states = { "climate.one": "ignored" };
    await section.refresh();
    await settle(section);
    expect(textOf(section)).toContain("Ignored: the quirk is unknown or not compatible");
  });

  it("shows an alert in the card of its underlying, with its severity, and no alert area without alert", async () => {
    await mount();
    expect(find(section, ".alerts")).toBeUndefined();
    server.alerts = [{ id: "a", key: "entity_disabled", severity: "warning", underlying: "climate.one", title: "Entity disabled", description: "The entity number.x is disabled." }];
    await section.refresh();
    await settle(section);
    const card = findAll(section, "vtherm-quirks-card")[0] as HTMLElement;
    expect(textOf(card)).toContain("Warning: Entity disabled");
    expect(textOf(card)).toContain("The entity number.x is disabled.");
  });

  it("shows an alert without underlying at the top of the section", async () => {
    server.alerts = [{ id: "g", key: "x", severity: "error", underlying: null, title: "General", description: "d" }];
    await mount();
    expect(section.shadowRoot?.querySelector(".alerts")?.textContent).toContain("General");
  });

  it("shows the detected quirk of an underlying without quirk", async () => {
    await mount();
    expect(textOf(findAll(section, "vtherm-quirks-card")[1] as HTMLElement)).toContain("Detected quirk: Sonoff TRV-ZBT");
  });

  it("draws server texts as text only", async () => {
    const hostile = "<img src=x onerror=alert(1)><script>alert(2)</script>";
    server.thermostat = { ...server.thermostat, underlyings: [{ underlying: hostile, quirk: { ...ZBT_INFO, title: hostile, entities: { heating_position: hostile }, options: { delta: hostile } } }] };
    server.states = { [hostile]: "running" };
    server.alerts = [{ id: "h", key: "x", severity: "warning", underlying: hostile, title: hostile, description: `Name ${hostile}` }];
    await mount();
    const everything = [section, ...findAll(section, "*")];
    for (const element of everything) {
      expect(element.shadowRoot?.querySelector("img, script") ?? null).toBeNull();
    }
    expect(textOf(section)).toContain(hostile);
    expect(section.shadowRoot?.querySelector("img, script")).toBeNull();
  });
});

describe("refresh", () => {
  it("reads the status every 10 seconds, one request at a time, and stops when removed", async () => {
    vi.useFakeTimers();
    await mount();
    const base = server.count("status");
    await vi.advanceTimersByTimeAsync(9_000);
    expect(server.count("status")).toBe(base);
    await vi.advanceTimersByTimeAsync(1_500);
    expect(server.count("status")).toBe(base + 1);
    await vi.advanceTimersByTimeAsync(10_000);
    expect(server.count("status")).toBe(base + 2);
    section.remove();
    await vi.advanceTimersByTimeAsync(60_000);
    expect(server.count("status")).toBe(base + 2);
  });

  it("does not start a request while another is running", async () => {
    await mount();
    let release: (() => void) | undefined;
    server.overrides["vtherm_quirks/status"] = () => new Promise((resolve) => (release = () => resolve({ vtherm_id: "entry_salon", started: true, quirks: [], alerts: [] })));
    const before = server.count("status");
    const first = section.refresh();
    const second = section.refresh();
    expect(server.count("status")).toBe(before + 1);
    release?.();
    await Promise.all([first, second]);
  });

  it("keeps the last data with a notice after a failed refresh, and clears it after a good one", async () => {
    await mount();
    server.overrides["vtherm_quirks/status"] = () => {
      throw { code: "unknown" };
    };
    await section.refresh();
    await settle(section);
    expect(textOf(section)).toContain("Not up to date");
    expect(findAll(section, "vtherm-quirks-card")).toHaveLength(2);
    delete server.overrides["vtherm_quirks/status"];
    await section.refresh();
    await settle(section);
    expect(textOf(section)).not.toContain("Not up to date");
  });

  it("reads faster after a write", async () => {
    vi.useFakeTimers();
    await mount();
    find<HTMLButtonElement>(findAll(section, "vtherm-quirks-card")[1] as HTMLElement, ".add")?.click();
    await settle(section);
    find<HTMLButtonElement>(find(section, "vtherm-quirks-form") as HTMLElement, ".save")?.click();
    await settle(section);
    const base = server.count("status");
    await vi.advanceTimersByTimeAsync(7_000);
    expect(server.count("status")).toBe(base + 3);
  });
});

describe("language", () => {
  it("asks the descriptors again when hass has another language", async () => {
    await mount();
    expect(textOf(section)).toContain("Temperature delta");
    const base = server.count("describe");
    hass.setLanguage("fr");
    section.hass = { ...hass, language: "fr" } as never;
    await settle(section);
    expect(server.count("describe")).toBe(base + 1);
    expect(server.last("describe")).toMatchObject({ language: "fr" });
    expect(textOf(section)).toContain("Écart de température");
  });

  it("sends no request when hass changes but the language does not", async () => {
    await mount();
    const base = server.calls.length;
    section.hass = { ...hass } as never;
    await settle(section);
    expect(server.calls.length).toBe(base);
  });

  it("works with no language property given by the dashboard", async () => {
    await mount();
    expect((section as unknown as { language?: unknown }).language).toBe("en");
    expect(findAll(section, "vtherm-quirks-card")).toHaveLength(2);
  });
});
