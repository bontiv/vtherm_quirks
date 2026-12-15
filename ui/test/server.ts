import type { FakeHass } from "@vtherm/dashboard-sdk/testing";
import type { Alert, Candidates, QuirkDescriptor, QuirkInfo, QuirkState, Status, Thermostat } from "../src/api";

/** Descriptors of real quirks, as the server builds them (copied from `describe`, English). */
export const ZBT: QuirkDescriptor = {
  quirk: "sonoff_trv_zbt",
  title: "Sonoff TRV-ZBT",
  component: null,
  entities: [
    { key: "heating_position", domains: ["number"], required: true, label: "Heating valve position", description: "The opening degree entity." },
    { key: "sensor_select", domains: ["select", "switch"], required: true, label: "Temperature sensor", description: "" },
    { key: "open_window", domains: ["switch"], required: false, label: "Open window detection (optional)", description: "" },
  ],
  options: [
    { key: "temperature_source", type: "select", required: true, default: "local", label: "Normal temperature source", description: "Source restored after the kick.", choices: [{ value: "local", label: "Local (built-in sensor)" }, { value: "remote", label: "Remote (external temperature entity)" }] },
    { key: "delta", type: "number", required: true, default: 2, label: "Temperature delta", description: "Gap between the setpoint and the fake temperature.", min: 1.2, max: 5, step: 0.2, unit: "°C", mode: "slider" },
    { key: "hot_step", type: "boolean", required: true, default: false, label: "Hot step", description: "" },
  ],
};

export const EVOHOME: QuirkDescriptor = {
  quirk: "honeywell_evohome",
  title: "Honeywell Evohome (RAMSES CC)",
  component: null,
  entities: [],
  options: [{ key: "min_setpoint", type: "number", required: true, default: 6, label: "Minimum temperature sent", description: "", min: 5.5, max: 30, step: 0.5, unit: "°C", mode: "box" }],
};

export const EUROTRONIC: QuirkDescriptor = {
  quirk: "eurotronic_spzb0001",
  title: "Eurotronic Spirit Zigbee",
  component: null,
  entities: [{ key: "trv_mode", domains: ["select"], required: true, label: "TRV mode", description: "" }],
  options: [],
};

export const UNSUPPORTED: QuirkDescriptor = {
  quirk: "future",
  title: "Future quirk",
  component: null,
  entities: [],
  options: [
    { key: "mystery", type: "unsupported", required: true, default: "default value", label: "Mystery", description: "" },
    { key: "flag", type: "boolean", required: true, default: false, label: "Flag", description: "" },
  ],
};

export const FR: Record<string, string> = { "Temperature delta": "Écart de température", "Heating valve position": "Position de la vanne" };

export const ZBT_INFO: QuirkInfo = {
  quirk: "sonoff_trv_zbt",
  title: "Sonoff TRV-ZBT",
  entities: { heating_position: "number.trv_heating", sensor_select: "select.trv_sensor" },
  options: { temperature_source: "local", delta: 2, hot_step: false },
};

/** A fake server for the commands `vtherm_quirks/...`, with the calls it received. */
export class FakeServer {
  calls: Record<string, unknown>[] = [];
  thermostat: Thermostat = {
    vtherm_id: "entry_salon",
    name: "Salon",
    type: "thermostat_over_climate",
    eligible: true,
    entry_id: "entry_quirks",
    revision: "rev1",
    underlyings: [
      { underlying: "climate.one", quirk: ZBT_INFO },
      { underlying: "climate.two", quirk: null },
    ],
  };
  descriptors: QuirkDescriptor[] = [ZBT, EVOHOME, EUROTRONIC];
  states: Record<string, QuirkState> = { "climate.one": "running" };
  alerts: Alert[] = [];
  candidates: Candidates = {
    vtherm_id: "entry_salon",
    eligible: true,
    underlyings: [
      { underlying: "climate.one", detected: "sonoff_trv_zbt", quirks: [] },
      {
        underlying: "climate.two",
        detected: "sonoff_trv_zbt",
        quirks: [
          { quirk: "sonoff_trv_zbt", title: "Sonoff TRV-ZBT", detected: true, entities: { heating_position: "number.two_heating", sensor_select: "select.two_sensor", open_window: null } },
          { quirk: "honeywell_evohome", title: "Honeywell Evohome", detected: false, entities: {} },
        ],
      },
    ],
  };
  /** A handler that replaces the answer of a command: it can throw `{ code }`. */
  overrides: Record<string, (message: Record<string, unknown>) => unknown> = {};
  /** Fail the commands with this code. */
  failAll: string | undefined;
  language = "en";

  constructor(hass: FakeHass) {
    hass.setWebSocketHandler(async (message) => this.handle(message as Record<string, unknown>));
  }

  count(command: string): number {
    return this.calls.filter((call) => call["type"] === `vtherm_quirks/${command}`).length;
  }

  last(command: string): Record<string, unknown> | undefined {
    return [...this.calls].reverse().find((call) => call["type"] === `vtherm_quirks/${command}`);
  }

  private status(): Status {
    return {
      vtherm_id: "entry_salon",
      started: true,
      quirks: Object.entries(this.states).map(([underlying, state]) => ({ underlying, state })),
      alerts: this.alerts,
    };
  }

  private translate(descriptor: QuirkDescriptor, language: string): QuirkDescriptor {
    if (language !== "fr") {
      return descriptor;
    }
    return { ...descriptor, options: descriptor.options.map((option) => ({ ...option, label: FR[option.label] ?? option.label })), entities: descriptor.entities.map((role) => ({ ...role, label: FR[role.label] ?? role.label })) };
  }

  private async handle(message: Record<string, unknown>): Promise<unknown> {
    this.calls.push(message);
    const type = String(message["type"]);
    if (this.failAll !== undefined) {
      throw { code: this.failAll, message: this.failAll };
    }
    const override = this.overrides[type];
    if (override !== undefined) {
      return override(message);
    }
    switch (type) {
      case "vtherm_quirks/thermostat":
        return this.thermostat;
      case "vtherm_quirks/describe":
        return { quirks: this.descriptors.map((descriptor) => this.translate(descriptor, String(message["language"] ?? "en"))) };
      case "vtherm_quirks/candidates":
        return this.candidates;
      case "vtherm_quirks/status":
        return this.status();
      case "vtherm_quirks/create": {
        const descriptor = this.descriptors.find((item) => item.quirk === message["quirk"]);
        const info: QuirkInfo = { quirk: String(message["quirk"]), title: descriptor?.title ?? "", entities: message["entities"] as Record<string, string>, options: message["options"] as Record<string, unknown> };
        this.thermostat = { ...this.thermostat, revision: "rev2", underlyings: this.thermostat.underlyings.map((entry) => (entry.underlying === message["underlying"] ? { ...entry, quirk: info } : entry)) };
        this.states[String(message["underlying"])] = "not_started";
        return { saved: true, changed: true, reload_scheduled: true, thermostat: this.thermostat };
      }
      case "vtherm_quirks/update": {
        this.thermostat = {
          ...this.thermostat,
          revision: "rev3",
          underlyings: this.thermostat.underlyings.map((entry) => (entry.underlying === message["underlying"] && entry.quirk !== null ? { ...entry, quirk: { ...entry.quirk, entities: message["entities"] as Record<string, string>, options: message["options"] as Record<string, unknown> } } : entry)),
        };
        return { saved: true, changed: true, reload_scheduled: true, thermostat: this.thermostat };
      }
      case "vtherm_quirks/delete":
        this.thermostat = { ...this.thermostat, revision: "rev4", underlyings: this.thermostat.underlyings.map((entry) => (entry.underlying === message["underlying"] ? { ...entry, quirk: null } : entry)) };
        delete this.states[String(message["underlying"])];
        return { saved: true, changed: true, reload_scheduled: true, thermostat: this.thermostat };
      default:
        throw { code: "invalid_format", message: type };
    }
  }
}

/** Every element below a node, through the shadow roots. */
export function descendants(node: ParentNode): HTMLElement[] {
  const found: HTMLElement[] = [];
  for (const child of Array.from(node.querySelectorAll<HTMLElement>("*"))) {
    found.push(child);
    if (child.shadowRoot !== null) {
      found.push(...descendants(child.shadowRoot));
    }
  }
  return found;
}

/** Find an element in the section and its shadow roots. */
export function find<T extends HTMLElement = HTMLElement>(root: HTMLElement, selector: string): T | undefined {
  return descendants(root.shadowRoot ?? root).find((element) => element.matches(selector)) as T | undefined;
}

export function findAll<T extends HTMLElement = HTMLElement>(root: HTMLElement, selector: string): T[] {
  return descendants(root.shadowRoot ?? root).filter((element) => element.matches(selector)) as T[];
}

/** All the text shown by an element and its shadow roots. */
export function textOf(root: HTMLElement): string {
  return [root.shadowRoot?.textContent ?? root.textContent ?? "", ...descendants(root.shadowRoot ?? root).map((element) => element.shadowRoot?.textContent ?? "")].join(" ");
}

type Updatable = HTMLElement & { updateComplete?: Promise<boolean> };

/** Let the promises and the rendering of an element and of its children settle. */
export async function settle(element: Updatable, rounds = 10): Promise<void> {
  for (let index = 0; index < rounds; index += 1) {
    await element.updateComplete;
    for (const child of descendants(element.shadowRoot ?? element) as Updatable[]) {
      await child.updateComplete;
    }
    await Promise.resolve();
    await Promise.resolve();
  }
}