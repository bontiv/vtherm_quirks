// @vitest-environment happy-dom
import { createFakeHass, defineHaControlMocks, resetHaControls } from "@vtherm/dashboard-sdk/testing";
import type { FakeHass, MockHaElement } from "@vtherm/dashboard-sdk/testing";
import { afterEach, beforeAll, beforeEach, describe, expect, it } from "vitest";
import "../src/section";
import type { QuirksSection } from "../src/section";
import { FakeServer, find, findAll, settle, textOf } from "./server";

// The section drawn with the components of Home Assistant, simulated by the SDK. The fallbacks are tested in the other files, where
// the fake dashboard defines none.
let hass: FakeHass;
let server: FakeServer;
let section: QuirksSection;

beforeAll(() => {
  defineHaControlMocks();
  resetHaControls();
});

async function mount(): Promise<void> {
  section = document.createElement("vtherm-quirks-section") as QuirksSection;
  Object.assign(section, { hass, thermostatId: "entry_salon" });
  document.body.append(section);
  await settle(section);
}

const card = (index: number): HTMLElement => findAll(section, "vtherm-quirks-card")[index] as HTMLElement;
const control = (root: HTMLElement, selector: string): MockHaElement => find(root, selector) as MockHaElement;

beforeEach(() => {
  hass = createFakeHass({ language: "en" });
  server = new FakeServer(hass);
});

afterEach(() => {
  document.body.replaceChildren();
});

describe("the card of the section", () => {
  it("is one ha-card whose header is the title, around both underlyings", async () => {
    await mount();
    const cards = section.shadowRoot?.querySelectorAll<MockHaElement>("ha-card") ?? [];
    expect(cards).toHaveLength(1);
    expect(cards[0]?.header).toBe("Quirks");
    expect(cards[0]?.querySelectorAll("vtherm-quirks-card")).toHaveLength(2);
    expect(section.shadowRoot?.querySelector(".card")).toBeNull();
  });

  it("holds the read error as an error alert, with a plain retry button", async () => {
    server.failAll = "boom";
    await mount();
    const error = section.shadowRoot?.querySelector<MockHaElement>("ha-card ha-alert");
    expect(error?.alertType).toBe("error");
    expect(error?.textContent).toContain("cannot be read (boom)");
    expect(control(section, "ha-button.retry").appearance).toBe("plain");
  });

  it("shows the stale notice as a warning alert", async () => {
    await mount();
    server.overrides["vtherm_quirks/status"] = () => {
      throw { code: "unknown" };
    };
    await section.refresh();
    await settle(section);
    const notice = section.shadowRoot?.querySelector<MockHaElement>("ha-alert.notice");
    expect(notice?.alertType).toBe("warning");
    expect(notice?.textContent).toContain("Not up to date");
  });
});

describe("the blocks of the underlyings", () => {
  it("draw Home Assistant buttons only: Add filled brand, Edit plain, Delete plain danger", async () => {
    await mount();
    expect(findAll(section, "button")).toHaveLength(0);
    const add = control(card(1), "ha-button.add");
    expect(add.appearance).toBe("filled");
    expect(add.getAttribute("variant")).toBe("brand");
    expect(control(card(0), "ha-button.edit").appearance).toBe("plain");
    const remove = control(card(0), "ha-button.delete");
    expect(remove.appearance).toBe("plain");
    expect(remove.getAttribute("variant")).toBe("danger");
  });

  it("draw an alert of the status in a ha-alert of the type of its severity, with the severity as text", async () => {
    server.alerts = [{ id: "a", key: "entity_disabled", severity: "warning", underlying: "climate.one", title: "Entity disabled", description: "The entity number.x is disabled." }];
    await mount();
    const element = control(card(0), "ha-alert");
    expect(element.alertType).toBe("warning");
    expect(element.textContent).toContain("Warning: Entity disabled");
    expect(element.textContent).toContain("The entity number.x is disabled.");
  });

  it("disable every action while a write runs", async () => {
    await mount();
    let release: (() => void) | undefined;
    const after = { ...server.thermostat, revision: "rev4", underlyings: server.thermostat.underlyings.map((entry) => ({ ...entry, quirk: null })) };
    server.overrides["vtherm_quirks/delete"] = () => new Promise((resolve) => (release = () => resolve({ saved: true, changed: true, reload_scheduled: true, thermostat: after })));
    control(card(0), "ha-button.delete").click();
    await settle(section);
    find(card(0), ".confirm")?.click();
    await settle(section);
    expect(control(card(0), "ha-button.edit").disabled).toBe(true);
    expect(control(card(1), "ha-button.add").disabled).toBe(true);
    release?.();
    await settle(section);
    expect(textOf(card(0))).toContain("No quirk");
  });
});

describe("the form", () => {
  it("has a filled Save, a plain Cancel and the restart notice as an info alert above them", async () => {
    await mount();
    control(card(1), "ha-button.add").click();
    await settle(section);
    const root = (find(section, "vtherm-quirks-form") as HTMLElement).shadowRoot as ShadowRoot;
    const notice = root.querySelector<MockHaElement>("ha-alert.notice") as MockHaElement;
    expect(notice.alertType).toBe("info");
    const bar = root.querySelector(".actions") as HTMLElement;
    expect(notice.compareDocumentPosition(bar) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    const buttons = Array.from(bar.querySelectorAll<MockHaElement>("ha-button"));
    expect(buttons.map((item) => [item.className, item.appearance])).toEqual([
      ["cancel", "plain"],
      ["save", "filled"],
    ]);
  });

  it("shows a write error as an error alert", async () => {
    await mount();
    control(card(0), "ha-button.edit").click();
    await settle(section);
    server.overrides["vtherm_quirks/update"] = () => {
      throw { code: "boom" };
    };
    const delta = findAll(find(section, "vtherm-quirks-form") as HTMLElement, "ha-selector").find((item) => (item as MockHaElement).label === "Temperature delta") as MockHaElement;
    delta.change(3);
    await settle(section);
    control(find(section, "vtherm-quirks-form") as HTMLElement, "ha-button.save").click();
    await settle(section);
    const message = control(find(section, "vtherm-quirks-form") as HTMLElement, "ha-alert.message");
    expect(message.alertType).toBe("error");
    expect(message.textContent).toContain("cannot be saved (boom)");
  });
});

describe("the delete confirmation", () => {
  async function openDialog(): Promise<{ confirm: HTMLElement; dialog: MockHaElement }> {
    await mount();
    control(card(0), "ha-button.delete").click();
    await settle(section);
    const confirm = find(card(0), "vtherm-quirks-confirm") as HTMLElement;
    return { confirm, dialog: confirm.shadowRoot?.querySelector("ha-dialog") as MockHaElement };
  }

  it("is an open ha-dialog with the title, the names, a plain Cancel with the focus and a filled danger Delete", async () => {
    const { confirm, dialog } = await openDialog();
    expect(dialog.open).toBe(true);
    expect(dialog.heading).toBe("Delete the quirk?");
    expect(dialog.textContent).toContain("Sonoff TRV-ZBT");
    expect(dialog.textContent).toContain("climate.one");
    const cancel = dialog.querySelector<MockHaElement>("ha-button.cancel") as MockHaElement;
    const remove = dialog.querySelector<MockHaElement>("ha-button.confirm") as MockHaElement;
    // The actions take the slots of the actions: of ha-dialog-footer in Home Assistant 2026, of the dialog before.
    expect([cancel.slot, cancel.appearance]).toEqual(["secondaryAction", "plain"]);
    expect([remove.slot, remove.appearance, remove.getAttribute("variant")]).toEqual(["primaryAction", "filled", "danger"]);
    expect(confirm.shadowRoot?.activeElement?.className).toBe("cancel");
    // The dialog of Home Assistant 2026 gives the focus to the child that has autofocus when it opens.
    expect(cancel.hasAttribute("autofocus")).toBe(true);
    expect(remove.hasAttribute("autofocus")).toBe(false);
    expect(server.count("delete")).toBe(0);
  });

  it("sends nothing when closed by Escape or a click outside, and gives the focus back to Delete", async () => {
    const { dialog } = await openDialog();
    dialog.dispatchEvent(new CustomEvent("closed"));
    await settle(section);
    expect(server.count("delete")).toBe(0);
    expect(find(card(0), "vtherm-quirks-confirm")).toBeUndefined();
    expect(card(0).shadowRoot?.activeElement?.className).toBe("delete");
  });

  it("ignores the closed event of an element inside the dialog", async () => {
    const { confirm, dialog } = await openDialog();
    dialog.querySelector("p")?.dispatchEvent(new CustomEvent("closed", { bubbles: true }));
    await settle(section);
    expect(find(card(0), "vtherm-quirks-confirm")).toBe(confirm);
  });

  it("sends one delete when Delete is pressed", async () => {
    const { dialog } = await openDialog();
    (dialog.querySelector("ha-button.confirm") as HTMLElement).click();
    dialog.dispatchEvent(new CustomEvent("closed"));
    await settle(section);
    expect(server.count("delete")).toBe(1);
    expect(textOf(card(0))).toContain("No quirk");
  });
});

describe("the delete confirmation in Home Assistant 2026", () => {
  // Defined last: it stays defined for the rest of this file.
  beforeAll(() => {
    if (customElements.get("ha-dialog-footer") === undefined) {
      customElements.define("ha-dialog-footer", class extends HTMLElement {});
    }
  });

  it("puts the actions in ha-dialog-footer, in its slots of the actions", async () => {
    await mount();
    control(card(0), "ha-button.delete").click();
    await settle(section);
    const dialog = (find(card(0), "vtherm-quirks-confirm") as HTMLElement).shadowRoot?.querySelector("ha-dialog") as HTMLElement;
    const footer = dialog.querySelector(":scope > ha-dialog-footer") as HTMLElement;
    expect(footer.slot).toBe("footer");
    expect(Array.from(footer.children, (item) => [item.className, item.slot])).toEqual([
      ["cancel", "secondaryAction"],
      ["confirm", "primaryAction"],
    ]);
  });
});
