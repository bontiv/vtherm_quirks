// @vitest-environment happy-dom
import { createFakeHass } from "@vtherm/dashboard-sdk/testing";
import type { FakeHass } from "@vtherm/dashboard-sdk/testing";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import "../src/section";
import type { QuirkForm } from "../src/quirk-form";
import type { QuirksSection } from "../src/section";
import { FakeServer, UNSUPPORTED, ZBT_INFO, find, findAll, settle, textOf } from "./server";

let hass: FakeHass;
let server: FakeServer;
let section: QuirksSection;

async function mount(): Promise<void> {
  section = document.createElement("vtherm-quirks-section") as QuirksSection;
  Object.assign(section, { hass, thermostatId: "entry_salon" });
  document.body.append(section);
  await settle(section);
}

const card = (index: number): HTMLElement => findAll(section, "vtherm-quirks-card")[index] as HTMLElement;
const form = (): QuirkForm => find(section, "vtherm-quirks-form") as QuirkForm;
const saveButton = (): HTMLButtonElement => find(form(), ".save") as HTMLButtonElement;

/** Type in a plain control of the form (the fake dashboard has no ha-selector). */
async function type(label: string, value: string): Promise<void> {
  const field = findAll(form(), "vtherm-quirks-field").find((item) => (item.shadowRoot?.textContent ?? "").includes(label)) as HTMLElement;
  const control = field.shadowRoot?.querySelector("input, select") as HTMLInputElement;
  control.value = value;
  control.dispatchEvent(new Event(control.tagName === "SELECT" ? "change" : "input", { bubbles: true }));
  await settle(section);
}

beforeEach(() => {
  hass = createFakeHass({ language: "en" });
  server = new FakeServer(hass);
});

afterEach(() => {
  document.body.replaceChildren();
});

describe("create", () => {
  it("preselects the detected quirk and prefills its entities, the options at their defaults", async () => {
    await mount();
    find<HTMLButtonElement>(card(1), ".add")?.click();
    await settle(section);
    const select = findAll(form(), "vtherm-quirks-field")[0]?.shadowRoot?.querySelector("select") as HTMLSelectElement;
    expect(select.value).toBe("sonoff_trv_zbt");
    const values = findAll(form(), "input").map((input) => (input as HTMLInputElement).value);
    expect(values).toContain("number.two_heating");
    expect(values).toContain("select.two_sensor");
    expect(textOf(form())).toContain("Saving restarts the quirks of this thermostat");
  });

  it("blocks Save while a required entity is empty, then sends one create command", async () => {
    await mount();
    find<HTMLButtonElement>(card(1), ".add")?.click();
    await settle(section);
    await type("Heating valve position", "");
    expect(saveButton().disabled).toBe(true);
    await type("Heating valve position", "number.two_heating");
    expect(saveButton().disabled).toBe(false);
    saveButton().click();
    await settle(section);
    expect(server.count("create")).toBe(1);
    expect(server.last("create")).toMatchObject({
      vtherm_id: "entry_salon",
      underlying: "climate.two",
      quirk: "sonoff_trv_zbt",
      revision: "rev1",
      entities: { heating_position: "number.two_heating", sensor_select: "select.two_sensor" },
      options: { temperature_source: "local", delta: 2, hot_step: false },
    });
    expect(find(section, "vtherm-quirks-form")).toBeUndefined();
    expect(textOf(card(1))).toContain("Sonoff TRV-ZBT");
  });

  it("replaces the roles and the options when another quirk is chosen", async () => {
    await mount();
    find<HTMLButtonElement>(card(1), ".add")?.click();
    await settle(section);
    await type("Quirk", "honeywell_evohome");
    expect(textOf(form())).toContain("Minimum temperature sent");
    expect(textOf(form())).not.toContain("Heating valve position");
  });

  it("shows only the entities, and a note, for a quirk without option", async () => {
    await mount();
    find<HTMLButtonElement>(card(1), ".add")?.click();
    await settle(section);
    await type("Quirk", "eurotronic_spzb0001");
    expect(textOf(form())).toContain("TRV mode");
    expect(textOf(form())).toContain("This quirk has no option");
  });

  it("does not touch the draft of the thermostat", async () => {
    const proposals: unknown[] = [];
    await mount();
    Object.assign(section, { proposeChanges: (changes: unknown) => proposals.push(changes), draft: { dirty: true, saving: false, messages: [], save: () => Promise.resolve("success"), discard: () => undefined } });
    find<HTMLButtonElement>(card(1), ".add")?.click();
    await settle(section);
    saveButton().click();
    await settle(section);
    expect(proposals).toEqual([]);
    expect(server.calls.every((call) => String(call["type"]).startsWith("vtherm_quirks/"))).toBe(true);
  });
});

describe("edit", () => {
  async function openEdit(): Promise<void> {
    await mount();
    find<HTMLButtonElement>(card(0), ".edit")?.click();
    await settle(section);
  }

  it("starts with the stored values and Save disabled", async () => {
    await openEdit();
    expect(saveButton().disabled).toBe(true);
    expect(findAll(form(), "input").map((input) => (input as HTMLInputElement).value)).toContain("number.trv_heating");
  });

  it("sends one update with the revision when an option changed", async () => {
    await openEdit();
    await type("Temperature delta", "3.4");
    expect(saveButton().disabled).toBe(false);
    saveButton().click();
    await settle(section);
    expect(server.count("update")).toBe(1);
    expect(server.last("update")).toMatchObject({ underlying: "climate.one", revision: "rev1", options: { delta: 3.4, temperature_source: "local", hot_step: false } });
  });

  it("sends nothing when cancelled", async () => {
    await openEdit();
    await type("Temperature delta", "3.4");
    (find(form(), ".cancel") as HTMLButtonElement).click();
    await settle(section);
    expect(find(section, "vtherm-quirks-form")).toBeUndefined();
    expect(server.count("update")).toBe(0);
  });

  it("sends the stored value of an unsupported option, not its default", async () => {
    server.descriptors = [UNSUPPORTED];
    server.thermostat = { ...server.thermostat, underlyings: [{ underlying: "climate.one", quirk: { quirk: "future", title: "Future quirk", entities: {}, options: { mystery: "stored value", flag: false } } }] };
    await mount();
    find<HTMLButtonElement>(card(0), ".edit")?.click();
    await settle(section);
    expect(textOf(form())).toContain("This option cannot be edited here");
    const flag = findAll(form(), "vtherm-quirks-field").find((item) => (item.shadowRoot?.textContent ?? "").includes("Flag")) as HTMLElement;
    const checkbox = flag.shadowRoot?.querySelector("input") as HTMLInputElement;
    checkbox.checked = true;
    checkbox.dispatchEvent(new Event("change", { bubbles: true }));
    await settle(section);
    saveButton().click();
    await settle(section);
    expect(server.last("update")).toMatchObject({ options: { mystery: "stored value", flag: true } });
  });
});

describe("server errors", () => {
  it("shows the field errors under the fields and keeps the typed values", async () => {
    await mount();
    find<HTMLButtonElement>(card(0), ".edit")?.click();
    await settle(section);
    server.overrides["vtherm_quirks/update"] = () => ({ saved: false, changed: false, reload_scheduled: false, errors: { delta: "invalid", "entities.heating_position": "invalid_domain" }, thermostat: server.thermostat });
    await type("Temperature delta", "4.4");
    saveButton().click();
    await settle(section);
    const delta = findAll(form(), "vtherm-quirks-field").find((item) => (item.shadowRoot?.textContent ?? "").includes("Temperature delta")) as HTMLElement;
    expect(delta.shadowRoot?.querySelector('[role="alert"]')?.textContent).toContain("Invalid value");
    expect(delta.shadowRoot?.querySelector("input")?.getAttribute("aria-describedby")).toContain("-error");
    expect(textOf(form())).toContain("This kind of entity is not accepted here");
    expect((delta.shadowRoot?.querySelector("input") as HTMLInputElement).value).toBe("4.4");
  });

  it.each(["stale_revision", "already_configured"])("reads again and tells the user on %s", async (code) => {
    await mount();
    find<HTMLButtonElement>(card(0), ".edit")?.click();
    await settle(section);
    await type("Temperature delta", "3");
    server.overrides["vtherm_quirks/update"] = () => {
      throw { code };
    };
    const reads = server.count("thermostat");
    saveButton().click();
    await settle(section);
    expect(server.count("thermostat")).toBe(reads + 1);
    expect(find(section, "vtherm-quirks-form")).toBeUndefined();
    expect(textOf(section)).toContain("The configuration changed elsewhere");
  });

  it("keeps the form and the typed values on a connection failure", async () => {
    await mount();
    find<HTMLButtonElement>(card(0), ".edit")?.click();
    await settle(section);
    await type("Temperature delta", "3.4");
    server.overrides["vtherm_quirks/update"] = () => {
      throw new Error("connection lost");
    };
    saveButton().click();
    await settle(section);
    expect(form()).toBeDefined();
    expect(textOf(form())).toContain("cannot be saved");
    const delta = findAll(form(), "vtherm-quirks-field").find((item) => (item.shadowRoot?.textContent ?? "").includes("Temperature delta")) as HTMLElement;
    expect((delta.shadowRoot?.querySelector("input") as HTMLInputElement).value).toBe("3.4");
  });
});

describe("layout of the form", () => {
  it("puts the restart notice above the actions bar, then Cancel before Save, Save filled", async () => {
    await mount();
    find<HTMLButtonElement>(card(1), ".add")?.click();
    await settle(section);
    const root = form().shadowRoot as ShadowRoot;
    const notice = root.querySelector(".notice") as HTMLElement;
    const bar = root.querySelector(".actions") as HTMLElement;
    expect(notice.textContent).toContain("Saving restarts the quirks");
    expect(notice.compareDocumentPosition(bar) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(Array.from(bar.querySelectorAll("button"), (item) => item.className)).toEqual(["cancel", "save"]);
    expect(bar.querySelector(".save")?.getAttribute("data-appearance")).toBe("filled");
    expect(bar.querySelector(".cancel")?.getAttribute("data-appearance")).toBe("plain");
    expect(Array.from(root.querySelectorAll("h3"), (item) => item.textContent)).toEqual(["Entities", "Options"]);
  });

  it("keeps the form inside the block of its underlying, with its title", async () => {
    await mount();
    find<HTMLButtonElement>(card(1), ".add")?.click();
    await settle(section);
    const block = section.shadowRoot?.querySelector(".underlying.editing") as HTMLElement;
    expect(block.querySelector(".underlying-title")?.textContent).toContain("climate.two");
    expect(block.querySelector("vtherm-quirks-form")).not.toBeNull();
    expect(section.shadowRoot?.querySelectorAll(".underlying")).toHaveLength(2);
  });
});

describe("delete", () => {
  it("sends nothing before the confirmation, names the quirk and the underlying, and moves the focus", async () => {
    await mount();
    const target = card(0);
    find<HTMLButtonElement>(target, ".delete")?.click();
    await settle(section);
    const confirm = find(target, "vtherm-quirks-confirm") as HTMLElement;
    expect(confirm.shadowRoot?.textContent).toContain("Sonoff TRV-ZBT");
    expect(confirm.shadowRoot?.textContent).toContain("climate.one");
    expect(confirm.shadowRoot?.textContent).toContain("device keeps the last values");
    expect(server.count("delete")).toBe(0);
    expect(confirm.shadowRoot?.activeElement?.className).toBe("cancel");
    (confirm.shadowRoot?.querySelector(".cancel") as HTMLButtonElement).click();
    await settle(section);
    expect(server.count("delete")).toBe(0);
    expect(find(target, "vtherm-quirks-confirm")).toBeUndefined();
    expect(target.shadowRoot?.activeElement?.className).toBe("delete");
  });

  it("sends one delete with the revision once confirmed, then shows the underlying without quirk", async () => {
    await mount();
    find<HTMLButtonElement>(card(0), ".delete")?.click();
    await settle(section);
    find<HTMLButtonElement>(card(0), ".confirm")?.click();
    await settle(section);
    expect(server.count("delete")).toBe(1);
    expect(server.last("delete")).toMatchObject({ underlying: "climate.one", revision: "rev1" });
    expect(textOf(card(0))).toContain("No quirk");
    expect(find(card(0), ".add")).toBeDefined();
  });
});

describe("sources", () => {
  it("do not use unsafeHTML, innerHTML or insertAdjacentHTML", async () => {
    const { readdirSync, readFileSync } = await import("node:fs");
    const { join } = await import("node:path");
    const directory = join(process.cwd(), "src");
    for (const file of readdirSync(directory)) {
      const text = readFileSync(join(directory, file), "utf-8");
      expect(text, file).not.toMatch(/unsafeHTML|innerHTML|insertAdjacentHTML/);
    }
  });

  it("show no quirk in the last quirk state", async () => {
    server.thermostat = { ...server.thermostat, underlyings: [{ underlying: "climate.one", quirk: ZBT_INFO }] };
    await mount();
    find<HTMLButtonElement>(card(0), ".delete")?.click();
    await settle(section);
    find<HTMLButtonElement>(card(0), ".confirm")?.click();
    await settle(section);
    expect(textOf(card(0))).toContain("No quirk");
  });
});
