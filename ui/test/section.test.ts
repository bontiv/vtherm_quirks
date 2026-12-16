// @vitest-environment happy-dom
import { createFakeHass } from "@vtherm/dashboard-sdk/testing";
import type { FakeHass } from "@vtherm/dashboard-sdk/testing";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { displayValue } from "../src/quirk-card";
import "../src/section";
import type { QuirksSection } from "../src/section";
import { translations } from "../src/translations";
import { FakeServer, ZBT, ZBT_INFO, find, findAll, settle, textOf } from "./server";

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

describe("card", () => {
  // The fake dashboard defines no component of Home Assistant: these are the fallbacks.
  it("draws one card with the title of the section around both underlyings", async () => {
    await mount();
    const cards = section.shadowRoot?.querySelectorAll(".card") ?? [];
    expect(cards).toHaveLength(1);
    expect(cards[0]?.querySelector("h2")?.textContent).toBe("Quirks");
    expect(cards[0]?.querySelectorAll(".card-content vtherm-quirks-card")).toHaveLength(2);
    expect(cards[0]?.querySelectorAll(".underlying")).toHaveLength(2);
  });

  it("draws the loading text inside the card", async () => {
    section = document.createElement("vtherm-quirks-section") as QuirksSection;
    Object.assign(section, { hass, thermostatId: "entry_salon" });
    document.body.append(section);
    await section.updateComplete;
    expect(section.shadowRoot?.querySelector(".card .card-content [role=status]")?.textContent).toContain("Loading the quirks");
  });

  it("draws the error inside the card, as an alert, with the retry action", async () => {
    server.failAll = "boom";
    await mount();
    const content = section.shadowRoot?.querySelector(".card .card-content");
    expect(content?.querySelector(".fallback-alert.error[role=alert]")?.textContent).toContain("cannot be read (boom)");
    expect(content?.querySelector("button.retry")).not.toBeNull();
  });

  it("draws the actions of a block as plain buttons with their classes", async () => {
    await mount();
    const first = findAll(section, "vtherm-quirks-card")[0] as HTMLElement;
    expect(first.shadowRoot?.querySelector("button.edit")?.getAttribute("data-appearance")).toBe("plain");
    expect(first.shadowRoot?.querySelector("button.delete")?.getAttribute("data-variant")).toBe("danger");
    const second = findAll(section, "vtherm-quirks-card")[1] as HTMLElement;
    expect(second.shadowRoot?.querySelector("button.add")?.getAttribute("data-appearance")).toBe("filled");
  });
});

describe("summary values", () => {
  const option = (key: string) => ZBT.options.find((item) => item.key === key);

  it("gives the label of a choice, Yes or No, and a number with its unit", () => {
    expect(displayValue(option("temperature_source"), "local")).toBe("Local (built-in sensor)");
    expect(displayValue(option("temperature_source"), "other")).toBe("other");
    expect(displayValue(option("hot_step"), false)).toBe("No");
    expect(displayValue(option("hot_step"), true)).toBe("Yes");
    expect(displayValue(option("delta"), 2)).toBe("2 °C");
    expect(displayValue({ ...option("delta")!, unit: "%" } as never, 10)).toBe("10 %");
    expect(displayValue(undefined, "raw")).toBe("raw");
    expect(displayValue({ key: "x", type: "unsupported", required: false, default: null, label: "X", description: "" }, 3)).toBe("3");
  });

  it("shows readable values in the summary of a block", async () => {
    server.thermostat = { ...server.thermostat, underlyings: [{ underlying: "climate.one", quirk: { ...ZBT_INFO, options: { ...ZBT_INFO.options, unknown_key: "kept" } } }] };
    await mount();
    const text = textOf(findAll(section, "vtherm-quirks-card")[0] as HTMLElement);
    expect(text).toContain("Normal temperature source: Local (built-in sensor)");
    expect(text).toContain("Temperature delta: 2 °C");
    expect(text).toContain("Hot step: No");
    expect(text).toContain("unknown_key: kept");
  });

  it("says No in French", async () => {
    // The dashboard sets the language of the catalog of the plugin.
    await translations.setLanguage("fr");
    try {
      await mount();
      expect(textOf(findAll(section, "vtherm-quirks-card")[0] as HTMLElement)).toContain("Hot step: Non");
    } finally {
      await translations.setLanguage("en");
    }
  });
});

/** The color literals that a style must not hold: every color comes from a variable of the theme. */
const COLOR_LITERAL = /#[0-9a-fA-F]{3,8}\b|\brgba?\(|\bhsla?\(|:\s*[^;{}]*\b(white|black|red|green|blue|gray|grey|yellow|orange|purple|pink|brown|silver)\b/;

/** The text of the `css` blocks of a source. */
function stylesOf(source: string): string[] {
  return Array.from(source.matchAll(/css`([\s\S]*?)`/g), (match) => match[1] ?? "");
}

describe("styles", () => {
  it("find a color literal", () => {
    expect(stylesOf("const s = css`\n  .a {\n    color: #fff;\n  }\n`;").some((style) => COLOR_LITERAL.test(style))).toBe(true);
    expect(stylesOf("const s = css`.a { background: rgba(0, 0, 0, 0.5); }`;").some((style) => COLOR_LITERAL.test(style))).toBe(true);
    expect(stylesOf("const s = css`.a { border: 1px solid gray; }`;").some((style) => COLOR_LITERAL.test(style))).toBe(true);
    expect(stylesOf("const s = css`.a { color: var(--primary-text-color); }`;").some((style) => COLOR_LITERAL.test(style))).toBe(false);
  });

  it("take every color from the variables of the theme", async () => {
    const { readdirSync, readFileSync } = await import("node:fs");
    const { join } = await import("node:path");
    const directory = join(process.cwd(), "src");
    for (const file of readdirSync(directory)) {
      for (const style of stylesOf(readFileSync(join(directory, file), "utf-8"))) {
        expect(style, file).not.toMatch(COLOR_LITERAL);
      }
    }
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
