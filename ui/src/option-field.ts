import { ensureHaControls, haControlsStatus, selectorOf } from "@vtherm/dashboard-sdk";
import type { Hass, HaSelector } from "@vtherm/dashboard-sdk";
import { LitElement, css, html, nothing } from "lit";
import type { TemplateResult } from "lit";
import type { OptionDescriptor, RoleDescriptor } from "./api";
import { t } from "./translations";

/** What a field draws, with no text of its own: the label and the description come from the server. */
export type FieldSpec =
  | { kind: "boolean" }
  | { kind: "number"; min: number | undefined; max: number | undefined; step: number | "any" | undefined; unit: string | undefined; mode: "slider" | "box" }
  | { kind: "select"; choices: { value: string; label: string }[] }
  | { kind: "entity"; domains: string[] }
  | { kind: "unsupported" };

/** The field of an option descriptor. */
export function specOfOption(option: OptionDescriptor): FieldSpec {
  switch (option.type) {
    case "boolean":
      return { kind: "boolean" };
    case "number":
      return { kind: "number", min: option.min ?? undefined, max: option.max ?? undefined, step: option.step ?? undefined, unit: option.unit ?? undefined, mode: option.mode === "slider" ? "slider" : "box" };
    case "select":
      return { kind: "select", choices: option.choices };
    default:
      return { kind: "unsupported" };
  }
}

/** The field of an entity role. */
export function specOfRole(role: RoleDescriptor): FieldSpec {
  return { kind: "entity", domains: role.domains };
}

/** The selector of Home Assistant for a field. A slider is built by hand: `selectorOf` always gives a box. */
export function selectorFor(spec: FieldSpec): HaSelector | undefined {
  switch (spec.kind) {
    case "boolean":
      return selectorOf({ type: "boolean", key: "" });
    case "number": {
      const bounds = { ...(spec.min === undefined ? {} : { min: spec.min }), ...(spec.max === undefined ? {} : { max: spec.max }), ...(spec.step === undefined ? {} : { step: spec.step }), ...(spec.unit === undefined ? {} : { unit_of_measurement: spec.unit }) };
      if (spec.mode === "slider") {
        return { number: { ...bounds, mode: "slider" } };
      }
      return selectorOf({ type: "number", key: "", ...(spec.min === undefined ? {} : { min: spec.min }), ...(spec.max === undefined ? {} : { max: spec.max }), ...(spec.step === undefined ? {} : { step: spec.step }), ...(spec.unit === undefined ? {} : { unit: spec.unit }) });
    }
    case "select":
      return selectorOf({ type: "select", key: "", options: spec.choices });
    case "entity":
      return selectorOf({ type: "entity", key: "", domains: spec.domains });
    default:
      return undefined;
  }
}

let counter = 0;

/**
 * One option or one entity role of a quirk. It draws a `ha-selector` when Home Assistant has it and a plain control otherwise.
 * Every text (label, description, error, value) is drawn as text, never as HTML. It sends `value-changed` with `detail.value`.
 */
export class QuirkField extends LitElement {
  static override styles = css`
    /* The space between two fields of the native tabs: a helper text never touches the next label. */
    :host {
      display: block;
      margin: 0 0 12px;
      color: var(--primary-text-color);
    }
    .error {
      color: var(--error-color);
    }
    .help {
      color: var(--secondary-text-color);
    }
  `;
  static override properties = {
    hass: { attribute: false },
    spec: { attribute: false },
    label: { type: String },
    description: { type: String },
    required: { type: Boolean },
    error: { type: String },
    disabled: { type: Boolean },
    value: { attribute: false },
    _haReady: { state: true },
  };
  declare hass: Hass | undefined;
  declare spec: FieldSpec;
  declare label: string;
  declare description: string;
  declare required: boolean;
  declare error: string;
  declare disabled: boolean;
  declare value: unknown;
  declare _haReady: boolean;
  private readonly fieldId = `quirk-field-${counter++}`;

  constructor() {
    super();
    this.spec = { kind: "unsupported" };
    this.label = "";
    this.description = "";
    this.required = false;
    this.error = "";
    this.disabled = false;
    this._haReady = false;
  }

  override connectedCallback(): void {
    super.connectedCallback();
    this._haReady = haControlsStatus().defined["ha-selector"];
    void ensureHaControls().then((result) => {
      this._haReady = result.loaded;
    });
  }

  private emit(value: unknown): void {
    this.dispatchEvent(new CustomEvent("value-changed", { detail: { value }, bubbles: true, composed: true }));
  }

  /** The translated text of the error code of the server, or the code itself when it has no text. */
  private errorText(): string {
    if (this.error === "") {
      return "";
    }
    const key = `field_error.${this.error}`;
    const text = t(key as never) as string;
    return text === key ? this.error : text;
  }

  private describedBy(): string | undefined {
    const ids = [this.description === "" ? "" : `${this.fieldId}-help`, this.error === "" ? "" : `${this.fieldId}-error`].filter((id) => id !== "");
    return ids.length === 0 ? undefined : ids.join(" ");
  }

  private renderHa(selector: HaSelector): TemplateResult {
    return html`<ha-selector
      .hass=${this.hass}
      .selector=${selector}
      .value=${this.value}
      .label=${this.label}
      .helper=${this.description}
      .required=${this.required}
      .disabled=${this.disabled}
      .error=${this.errorText()}
      aria-describedby=${this.describedBy() ?? nothing}
      @value-changed=${(event: CustomEvent<{ value: unknown }>) => {
        event.stopPropagation();
        this.emit(event.detail.value);
      }}
    ></ha-selector>`;
  }

  private renderPlain(): TemplateResult {
    const spec = this.spec;
    const describedBy = this.describedBy() ?? nothing;
    switch (spec.kind) {
      case "boolean":
        return html`<input id=${this.fieldId} type="checkbox" .checked=${this.value === true} ?disabled=${this.disabled} aria-describedby=${describedBy} @change=${(event: Event) => this.emit((event.target as HTMLInputElement).checked)} />`;
      case "number":
        return html`<input
          id=${this.fieldId}
          type=${spec.mode === "slider" ? "range" : "number"}
          min=${spec.min ?? nothing}
          max=${spec.max ?? nothing}
          step=${spec.step ?? nothing}
          .value=${this.value === undefined || this.value === null ? "" : String(this.value)}
          ?disabled=${this.disabled}
          aria-describedby=${describedBy}
          @input=${(event: Event) => {
            const text = (event.target as HTMLInputElement).value;
            this.emit(text === "" ? undefined : Number(text));
          }}
        />${spec.unit === undefined ? nothing : html` <span>${spec.unit}</span>`}`;
      case "select":
        return html`<select id=${this.fieldId} ?disabled=${this.disabled} aria-describedby=${describedBy} @change=${(event: Event) => this.emit((event.target as HTMLSelectElement).value)}>
          ${spec.choices.map((choice) => html`<option value=${choice.value} ?selected=${choice.value === this.value}>${choice.label}</option>`)}
        </select>`;
      case "entity":
        return html`<input id=${this.fieldId} type="text" .value=${typeof this.value === "string" ? this.value : ""} ?disabled=${this.disabled} placeholder=${spec.domains.map((domain) => `${domain}.`).join(", ")} aria-describedby=${describedBy} @input=${(event: Event) => this.emit((event.target as HTMLInputElement).value)} />`;
      default:
        return html`<span id=${this.fieldId}>${String(this.value ?? "")}</span>`;
    }
  }

  protected override render(): TemplateResult {
    const selector = this._haReady ? selectorFor(this.spec) : undefined;
    const errorText = this.error === "" ? nothing : html`<div id="${this.fieldId}-error" class="error" role="alert">${this.errorText()}</div>`;
    if (selector !== undefined) {
      return html`${this.renderHa(selector)}${errorText}`;
    }
    return html`<label for=${this.fieldId}>${this.label}${this.required ? html` <span>(${t("form.required")})</span>` : nothing}</label>
      ${this.renderPlain()}
      ${this.description === "" ? nothing : html`<div id="${this.fieldId}-help" class="help">${this.description}</div>`}
      ${this.spec.kind === "unsupported" ? html`<div class="help">${t("form.unsupported")}</div>` : nothing}
      ${errorText}`;
  }
}

if (customElements.get("vtherm-quirks-field") === undefined) {
  customElements.define("vtherm-quirks-field", QuirkField);
}
