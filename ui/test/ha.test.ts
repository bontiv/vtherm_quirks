// @vitest-environment happy-dom
import { defineHaControlMocks } from "@vtherm/dashboard-sdk/testing";
import type { MockHaElement } from "@vtherm/dashboard-sdk/testing";
import { render } from "lit";
import { afterEach, beforeAll, describe, expect, it } from "vitest";
import { alert, alertType, button, card, focusWhenDrawn } from "../src/ha";

function draw(template: unknown): HTMLElement {
  const container = document.createElement("div");
  document.body.append(container);
  render(template, container);
  return container;
}

afterEach(() => {
  document.body.replaceChildren();
});

describe("alertType", () => {
  it.each([
    ["error", "error"],
    ["critical", "error"],
    ["CRITICAL", "error"],
    ["warning", "warning"],
    ["info", "info"],
    ["something", "info"],
  ])("gives %s the type %s", (severity, type) => {
    expect(alertType(severity)).toBe(type);
  });
});

// The fallbacks first: once the mocks are defined, they cannot be removed from the page of this file.
describe("without the components of Home Assistant", () => {
  it("draws a plain button with the same text, class and state", () => {
    let clicks = 0;
    const container = draw(button("Save", { className: "save", appearance: "filled", variant: "danger", disabled: false, onClick: () => (clicks += 1) }));
    const control = container.querySelector("button") as HTMLButtonElement;
    expect(control.className).toBe("save");
    expect(control.textContent?.trim()).toBe("Save");
    expect(control.dataset["appearance"]).toBe("filled");
    expect(control.dataset["variant"]).toBe("danger");
    control.click();
    expect(clicks).toBe(1);
    render(button("Save", { className: "save", disabled: true, onClick: () => (clicks += 1) }), container);
    expect((container.querySelector("button") as HTMLButtonElement).disabled).toBe(true);
    expect((container.querySelector("button") as HTMLButtonElement).dataset["appearance"]).toBe("plain");
  });

  it("draws an alert as a block with the text and a role", () => {
    expect(draw(alert("error", "Broken")).querySelector(".fallback-alert.error")?.getAttribute("role")).toBe("alert");
    const info = draw(alert("info", "Note")).querySelector(".fallback-alert.info") as HTMLElement;
    expect(info.getAttribute("role")).toBe("status");
    expect(info.textContent).toBe("Note");
  });

  it("draws a card with the title as a heading", () => {
    const container = draw(card("Quirks", "body"));
    expect(container.querySelector(".card h2")?.textContent).toBe("Quirks");
    expect(container.querySelector(".card .card-content")?.textContent).toBe("body");
  });
});

describe("with the components of Home Assistant", () => {
  beforeAll(() => {
    defineHaControlMocks();
  });

  it("draws a ha-button with its appearance, variant, class and disabled state, and calls the handler", () => {
    let clicks = 0;
    const container = draw(button("Delete", { className: "delete", appearance: "filled", variant: "danger", size: "small", onClick: () => (clicks += 1) }));
    const control = container.querySelector("ha-button") as MockHaElement;
    expect(container.querySelector("button")).toBeNull();
    expect(control.className).toBe("delete");
    expect(control.appearance).toBe("filled");
    expect(control.getAttribute("variant")).toBe("danger");
    expect(control.getAttribute("size")).toBe("small");
    expect(control.disabled).toBe(false);
    expect(control.textContent?.trim()).toBe("Delete");
    control.click();
    expect(clicks).toBe(1);
  });

  it("draws a plain ha-button by default, with no variant", () => {
    const control = draw(button("Edit", { className: "edit", disabled: true, onClick: () => undefined })).querySelector("ha-button") as MockHaElement;
    expect(control.appearance).toBe("plain");
    expect(control.hasAttribute("variant")).toBe(false);
    expect(control.disabled).toBe(true);
  });

  it("draws a ha-alert with its type", () => {
    const element = draw(alert("warning", "Careful")).querySelector("ha-alert") as MockHaElement;
    expect(element.alertType).toBe("warning");
    expect(element.textContent).toBe("Careful");
  });

  it("draws a ha-card with its header", () => {
    const element = draw(card("Quirks", "body")).querySelector("ha-card") as MockHaElement;
    expect(element.header).toBe("Quirks");
    expect(element.querySelector(".card-content")?.textContent).toBe("body");
  });
});

describe("focusWhenDrawn", () => {
  it("gives the focus once the control is drawn, and does not break when the control cannot take it yet", async () => {
    const target = document.createElement("button");
    document.body.append(target);
    focusWhenDrawn(target);
    await Promise.resolve();
    await Promise.resolve();
    expect(document.activeElement).toBe(target);
    const broken = Object.assign(document.createElement("div"), {
      focus: () => {
        throw new TypeError("Cannot read properties of null (reading 'focus')");
      },
    });
    focusWhenDrawn(broken);
    await Promise.resolve();
    await Promise.resolve();
    focusWhenDrawn(null);
  });
});
