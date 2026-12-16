import { LitElement, css, html, nothing } from "lit";
import type { TemplateResult } from "lit";
import type { Alert, OptionDescriptor, QuirkDescriptor, QuirkInfo, QuirkState } from "./api";
import "./confirm";
import { alert, alertType, button, focusWhenDrawn, haStyles, redrawWhenHaReady } from "./ha";
import { t } from "./translations";

/** The detail of the events `card-add`, `card-edit` and `card-delete`. */
export interface CardDetail {
  underlying: string;
}

/**
 * A stored option as its user reads it: the label of the choice of a select, Yes or No for a boolean, the value and its unit for a
 * number. A value without a descriptor, or of an unsupported field, is shown as stored.
 */
export function displayValue(option: OptionDescriptor | undefined, value: unknown): string {
  switch (option?.type) {
    case "select":
      return option.choices.find((choice) => choice.value === value)?.label ?? String(value);
    case "boolean":
      return typeof value === "boolean" ? t(value ? "value.yes" : "value.no") : String(value);
    case "number":
      return option.unit === null || option.unit === "" || typeof value !== "number" ? String(value) : `${String(value)} ${option.unit}`;
    default:
      return String(value);
  }
}

/** The alerts of the status, each in a `ha-alert` of the type of its severity, with the severity also given as text. */
export function renderStatusAlerts(alerts: readonly Alert[]): TemplateResult | typeof nothing {
  if (alerts.length === 0) {
    return nothing;
  }
  return html`<div class="alerts">
    ${alerts.map((item) => {
      const severity = item.severity.toLowerCase();
      const label = t(`alert.${severity}` as never) as string;
      return alert(alertType(severity), html`<strong>${label === `alert.${severity}` ? severity : label}: ${item.title}</strong><div>${item.description}</div>`, `alert ${severity}`);
    })}
  </div>`;
}

/**
 * One underlying of the thermostat, a block of the card of the section: its quirk (read-only summary), its state, its alerts and its
 * actions, or the action to add a quirk. Every text (names, labels, alerts, values) is drawn as text. The state and the severity are
 * words, not only colors.
 */
export class QuirkCard extends LitElement {
  static override styles = [
    haStyles,
    css`
      :host {
        display: block;
        color: var(--primary-text-color);
      }
      .title {
        margin-bottom: 4px;
        font-weight: 500;
      }
      .detected,
      .state,
      .summary-heading {
        color: var(--secondary-text-color);
      }
      .summary ul {
        margin: 4px 0 8px;
        padding-left: 20px;
      }
      /* A long entity id wraps instead of widening the card. */
      .summary li,
      .title {
        overflow-wrap: anywhere;
      }
      .actions {
        display: flex;
        flex-wrap: wrap;
        gap: 8px;
        margin-top: 8px;
      }
    `,
  ];
  static override properties = {
    underlying: { type: String },
    quirk: { attribute: false },
    descriptor: { attribute: false },
    state: { type: String },
    alerts: { attribute: false },
    detectedTitle: { type: String },
    canAdd: { type: Boolean },
    busy: { type: Boolean },
    _confirming: { state: true },
  };
  declare underlying: string;
  declare quirk: QuirkInfo | null;
  declare descriptor: QuirkDescriptor | undefined;
  declare state: QuirkState | undefined;
  declare alerts: Alert[];
  declare detectedTitle: string;
  declare canAdd: boolean;
  declare busy: boolean;
  declare _confirming: boolean;

  constructor() {
    super();
    this.underlying = "";
    this.quirk = null;
    this.alerts = [];
    this.detectedTitle = "";
    this.canAdd = true;
    this.busy = false;
    this._confirming = false;
  }

  override connectedCallback(): void {
    super.connectedCallback();
    redrawWhenHaReady(this);
  }

  private emit(name: "card-add" | "card-edit" | "card-delete"): void {
    this.dispatchEvent(new CustomEvent<CardDetail>(name, { detail: { underlying: this.underlying }, bubbles: true, composed: true }));
  }

  private closeConfirmation(): void {
    this._confirming = false;
    // The focus goes back to the control that opened the confirmation.
    void this.updateComplete.then(() => focusWhenDrawn(this.shadowRoot?.querySelector<HTMLElement>(".delete")));
  }

  private renderSummary(quirk: QuirkInfo): TemplateResult {
    const roles = new Map((this.descriptor?.entities ?? []).map((role) => [role.key, role.label]));
    const options = new Map((this.descriptor?.options ?? []).map((option) => [option.key, option]));
    const entities = Object.entries(quirk.entities);
    const values = Object.entries(quirk.options);
    return html`<div class="summary">
      ${entities.length === 0 ? nothing : html`<div class="summary-heading">${t("card.entities")}</div><ul>${entities.map(([key, value]) => html`<li>${roles.get(key) ?? key}: ${value}</li>`)}</ul>`}
      ${values.length === 0
        ? nothing
        : html`<div class="summary-heading">${t("card.options")}</div><ul>${values.map(([key, value]) => {
            const option = options.get(key);
            return html`<li>${option?.label ?? key}: ${displayValue(option, value)}</li>`;
          })}</ul>`}
    </div>`;
  }

  protected override render(): TemplateResult {
    const header = html`<div class="title">${t("card.underlying", { underlying: this.underlying })}</div>`;
    if (this.quirk === null) {
      return html`${header}
        <div>${t("card.no_quirk")}</div>
        ${this.detectedTitle === "" ? nothing : html`<div class="detected">${t("card.detected", { quirk: this.detectedTitle })}</div>`}
        ${renderStatusAlerts(this.alerts)}
        ${this.canAdd ? html`<div class="actions">${button(t("action.add"), { className: "add", appearance: "filled", variant: "brand", size: "small", disabled: this.busy, onClick: () => this.emit("card-add") })}</div>` : nothing}`;
    }
    const state = this.state === undefined ? "" : (t(`state.${this.state}` as never) as string);
    return html`${header}
      <div class="quirk">${this.quirk.title}</div>
      ${this.state === undefined ? nothing : html`<div class="state">${t("state.label", { state })}</div>`}
      ${renderStatusAlerts(this.alerts)} ${this.renderSummary(this.quirk)}
      ${this._confirming
        ? html`<vtherm-quirks-confirm
            .quirk=${this.quirk.title}
            .underlying=${this.underlying}
            @confirm=${() => {
              this._confirming = false;
              this.emit("card-delete");
            }}
            @cancel=${() => this.closeConfirmation()}
          ></vtherm-quirks-confirm>`
        : nothing}
      <div class="actions">
        ${button(t("action.edit"), { className: "edit", disabled: this.busy, onClick: () => this.emit("card-edit") })}
        ${button(t("action.delete"), { className: "delete", variant: "danger", disabled: this.busy, onClick: () => (this._confirming = true) })}
      </div>`;
  }
}

if (customElements.get("vtherm-quirks-card") === undefined) {
  customElements.define("vtherm-quirks-card", QuirkCard);
}
