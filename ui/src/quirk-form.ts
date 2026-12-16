import type { Hass } from "@vtherm/dashboard-sdk";
import { LitElement, css, html, nothing } from "lit";
import type { PropertyValues, TemplateResult } from "lit";
import type { CandidateQuirk, QuirkDescriptor, QuirkInfo } from "./api";
import { specOfOption, specOfRole } from "./option-field";
import "./option-field";
import { alert, button, haStyles, redrawWhenHaReady } from "./ha";
import { t } from "./translations";

/** What the form sends when the user saves. */
export interface FormSaveDetail {
  quirk: string;
  entities: Record<string, string>;
  options: Record<string, unknown>;
}

/** Same values, whatever the order of the keys. */
function same(left: unknown, right: unknown): boolean {
  const sort = (value: unknown): unknown =>
    value !== null && typeof value === "object" && !Array.isArray(value) ? Object.fromEntries(Object.entries(value as object).sort(([a], [b]) => (a < b ? -1 : 1)).map(([k, v]) => [k, sort(v)])) : value;
  return JSON.stringify(sort(left)) === JSON.stringify(sort(right));
}

/**
 * The form of a quirk, to create it or to edit it. It is drawn from the descriptors of the server and holds no rule of a quirk.
 * It sends `form-save` or `form-cancel`; the section does the call and gives back `errors`, `busy` and `message`.
 */
export class QuirkForm extends LitElement {
  static override styles = [
    haStyles,
    css`
      :host {
        display: block;
        color: var(--primary-text-color);
      }
      h3 {
        margin: 16px 0 8px;
        font-size: var(--ha-font-size-l, 16px);
        font-weight: 500;
      }
      /* The actions bar of the native cards, inside the block of the underlying: Cancel on the left, Save on the right. */
      .actions {
        display: flex;
        flex-wrap: nowrap;
        justify-content: space-between;
        align-items: center;
        gap: 8px;
        margin-top: 8px;
        padding: 8px 0 0;
        border-top: 1px solid var(--divider-color);
      }
    `,
  ];
  static override properties = {
    hass: { attribute: false },
    mode: { type: String },
    underlying: { type: String },
    descriptors: { attribute: false },
    candidates: { attribute: false },
    detected: { attribute: false },
    stored: { attribute: false },
    errors: { attribute: false },
    busy: { type: Boolean },
    message: { type: String },
    _quirk: { state: true },
    _entities: { state: true },
    _options: { state: true },
  };
  declare hass: Hass | undefined;
  declare mode: "create" | "edit";
  declare underlying: string;
  /** The quirks compatible with the thermostat. */
  declare descriptors: QuirkDescriptor[];
  /** Create only: what the discovery found for this underlying. */
  declare candidates: CandidateQuirk[];
  /** Create only: the quirk detected from the device, if any. */
  declare detected: string | null;
  /** Edit only: the stored quirk. */
  declare stored: QuirkInfo | null;
  declare errors: Record<string, string>;
  declare busy: boolean;
  declare message: string;
  declare _quirk: string;
  declare _entities: Record<string, string>;
  declare _options: Record<string, unknown>;
  private initialized = "";

  constructor() {
    super();
    this.mode = "create";
    this.underlying = "";
    this.descriptors = [];
    this.candidates = [];
    this.detected = null;
    this.stored = null;
    this.errors = {};
    this.busy = false;
    this.message = "";
    this._quirk = "";
    this._entities = {};
    this._options = {};
  }

  override connectedCallback(): void {
    super.connectedCallback();
    redrawWhenHaReady(this);
  }

  private descriptor(): QuirkDescriptor | undefined {
    return this.descriptors.find((descriptor) => descriptor.quirk === this._quirk);
  }

  /** Start with the stored values (edit), or with the detected quirk, its discovered entities and the defaults (create). */
  private start(quirk: string): void {
    const descriptor = this.descriptors.find((item) => item.quirk === quirk);
    this._quirk = quirk;
    if (this.mode === "edit" && this.stored !== null && this.stored.quirk === quirk) {
      this._entities = { ...this.stored.entities };
      this._options = Object.fromEntries((descriptor?.options ?? []).map((option) => [option.key, option.key in this.stored!.options ? this.stored!.options[option.key] : option.default]));
      return;
    }
    const found = this.candidates.find((candidate) => candidate.quirk === quirk)?.entities ?? {};
    this._entities = Object.fromEntries(Object.entries(found).filter((entry): entry is [string, string] => typeof entry[1] === "string" && entry[1] !== ""));
    this._options = Object.fromEntries((descriptor?.options ?? []).map((option) => [option.key, option.default]));
  }

  protected override willUpdate(changed: PropertyValues): void {
    const key = `${this.mode}:${this.underlying}`;
    if (this.initialized !== key && this.descriptors.length > 0) {
      this.initialized = key;
      const first = this.mode === "edit" ? (this.stored?.quirk ?? "") : (this.detected ?? this.candidates.find((candidate) => candidate.detected)?.quirk ?? this.descriptors[0]?.quirk ?? "");
      this.start(first);
    }
    super.willUpdate(changed);
  }

  private missingRequired(): boolean {
    return (this.descriptor()?.entities ?? []).some((role) => role.required && (this._entities[role.key] ?? "") === "");
  }

  private changed(): boolean {
    if (this.mode === "create" || this.stored === null) {
      return true;
    }
    return !same(this._entities, this.stored.entities) || (this.descriptor()?.options ?? []).some((option) => !same(this._options[option.key], option.key in this.stored!.options ? this.stored!.options[option.key] : option.default));
  }

  private save(): void {
    const entities = Object.fromEntries(Object.entries(this._entities).filter(([, value]) => value !== ""));
    this.dispatchEvent(new CustomEvent<FormSaveDetail>("form-save", { detail: { quirk: this._quirk, entities, options: { ...this._options } }, bubbles: true, composed: true }));
  }

  private cancel(): void {
    this.dispatchEvent(new CustomEvent("form-cancel", { bubbles: true, composed: true }));
  }

  protected override render(): TemplateResult {
    const descriptor = this.descriptor();
    if (descriptor === undefined) {
      return html`<p>${t("not_eligible")}</p>`;
    }
    const canSave = !this.busy && !this.missingRequired() && this.changed();
    const quirkChoices = this.descriptors.map((item) => ({ value: item.quirk, label: item.title }));
    return html`
      ${this.mode === "create"
        ? html`<vtherm-quirks-field
            .hass=${this.hass}
            .spec=${{ kind: "select", choices: quirkChoices }}
            .label=${t("form.quirk")}
            .value=${this._quirk}
            ?disabled=${this.busy}
            @value-changed=${(event: CustomEvent<{ value: string }>) => this.start(event.detail.value)}
          ></vtherm-quirks-field>`
        : html`<p>${descriptor.title}</p>`}
      ${descriptor.entities.length === 0 ? nothing : html`<h3>${t("form.entities")}</h3>`}
      ${descriptor.entities.map(
        (role) => html`<vtherm-quirks-field
          .hass=${this.hass}
          .spec=${specOfRole(role)}
          .label=${role.label}
          .description=${role.description}
          ?required=${role.required}
          .value=${this._entities[role.key]}
          .error=${this.errors[`entities.${role.key}`] ?? ""}
          ?disabled=${this.busy}
          @value-changed=${(event: CustomEvent<{ value: unknown }>) => {
            this._entities = { ...this._entities, [role.key]: typeof event.detail.value === "string" ? event.detail.value : "" };
          }}
        ></vtherm-quirks-field>`,
      )}
      ${descriptor.options.length === 0
        ? html`<p>${t("form.no_options")}</p>`
        : html`<h3>${t("form.options")}</h3>
            ${descriptor.options.map(
              (option) => html`<vtherm-quirks-field
                .hass=${this.hass}
                .spec=${specOfOption(option)}
                .label=${option.label}
                .description=${option.description}
                ?required=${option.required}
                .value=${this._options[option.key]}
                .error=${this.errors[option.key] ?? ""}
                ?disabled=${this.busy}
                @value-changed=${(event: CustomEvent<{ value: unknown }>) => {
                  this._options = { ...this._options, [option.key]: event.detail.value };
                }}
              ></vtherm-quirks-field>`,
            )}`}
      ${this.message === "" ? nothing : alert("error", this.message, "message")} ${alert("info", t("notice.restart"), "notice")}
      <div class="actions">
        ${button(t("action.cancel"), { className: "cancel", disabled: this.busy, onClick: () => this.cancel() })}
        ${button(t("action.save"), { className: "save", appearance: "filled", disabled: !canSave, onClick: () => this.save() })}
      </div>
    `;
  }
}

if (customElements.get("vtherm-quirks-form") === undefined) {
  customElements.define("vtherm-quirks-form", QuirkForm);
}
