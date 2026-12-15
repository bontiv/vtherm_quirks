// @vitest-environment happy-dom
import { defineHaControlMocks } from "@vtherm/dashboard-sdk/testing";
import type { MockHaElement } from "@vtherm/dashboard-sdk/testing";
import { afterEach, describe, expect, it } from "vitest";
import "../src/option-field";
import type { QuirkField } from "../src/option-field";
import { specOfOption, specOfRole } from "../src/option-field";
import { EVOHOME, ZBT, settle } from "./server";

defineHaControlMocks();

async function draw(props: Partial<Record<keyof QuirkField, unknown>>): Promise<{ field: QuirkField; selector: MockHaElement | null }> {
  const field = document.createElement("vtherm-quirks-field") as QuirkField;
  Object.assign(field, props);
  document.body.append(field);
  await settle(field);
  return { field, selector: field.shadowRoot?.querySelector<MockHaElement>("ha-selector") ?? null };
}

afterEach(() => {
  document.body.replaceChildren();
});

const option = (key: string) => ZBT.options.find((item) => item.key === key)!;

describe("a field drawn with ha-selector", () => {
  it("draws a boolean as a boolean selector with its label and description", async () => {
    const { selector } = await draw({ spec: specOfOption(option("hot_step")), label: "Hot step", description: "help", value: false });
    expect(selector?.selector).toEqual({ boolean: {} });
    expect(selector?.label).toBe("Hot step");
    expect(selector?.helper).toBe("help");
    expect(selector?.value).toBe(false);
  });

  it("draws a number in box mode with its bounds, step and unit", async () => {
    const { selector } = await draw({ spec: specOfOption(EVOHOME.options[0]!), label: "Min", value: 6 });
    expect(selector?.selector).toMatchObject({ number: { min: 5.5, max: 30, step: 0.5, unit_of_measurement: "°C", mode: "box" } });
  });

  it("keeps the slider mode, which selectorOf would turn into a box", async () => {
    const { selector } = await draw({ spec: specOfOption(option("delta")), label: "Delta", value: 2 });
    expect(selector?.selector).toEqual({ number: { min: 1.2, max: 5, step: 0.2, unit_of_measurement: "°C", mode: "slider" } });
  });

  it("draws a select with the labels of the choices", async () => {
    const { selector } = await draw({ spec: specOfOption(option("temperature_source")), label: "Source", value: "local" });
    expect(selector?.selector).toMatchObject({ select: { options: [{ value: "local", label: "Local (built-in sensor)" }, { value: "remote", label: "Remote (external temperature entity)" }] } });
  });

  it("draws an entity role with the domains of the role", async () => {
    const { selector } = await draw({ spec: specOfRole(ZBT.entities[1]!), label: "Sensor", required: true });
    expect(JSON.stringify(selector?.selector)).toContain("select");
    expect(JSON.stringify(selector?.selector)).toContain("switch");
    expect(selector?.required).toBe(true);
  });

  it("sends value-changed when the user changes the value", async () => {
    const { field, selector } = await draw({ spec: specOfOption(option("hot_step")), label: "Hot step", value: false });
    const received: unknown[] = [];
    field.addEventListener("value-changed", (event) => received.push((event as CustomEvent<{ value: unknown }>).detail.value));
    selector?.change(true);
    expect(received).toEqual([true]);
  });

  it("shows the error text of the server code and links it to the control", async () => {
    const { field, selector } = await draw({ spec: specOfOption(option("delta")), label: "Delta", description: "help", error: "invalid", value: 99 });
    expect(selector?.error).toBe("Invalid value.");
    expect(field.shadowRoot?.querySelector('[role="alert"]')?.textContent).toBe("Invalid value.");
    expect(selector?.getAttribute("aria-describedby")).toContain("-error");
  });

  it("draws labels and errors as text", async () => {
    const hostile = "<img src=x onerror=alert(1)><script>1</script>";
    const { field } = await draw({ spec: specOfOption(option("hot_step")), label: hostile, description: hostile, error: hostile, value: false });
    expect(field.shadowRoot?.querySelector("img, script")).toBeNull();
    expect(field.shadowRoot?.querySelector('[role="alert"]')?.textContent).toBe(hostile);
  });
});
