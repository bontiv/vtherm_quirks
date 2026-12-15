import { LitElement, css, html, nothing } from "lit";
import type { TemplateResult } from "lit";
import type { Alert, QuirkDescriptor, QuirkInfo, QuirkState } from "./api";
import "./confirm";
import { t } from "./translations";

/** The detail of the events `card-add`, `card-edit` and `card-delete`. */
export interface CardDetail {
  underlying: string;
}

/**
 * One underlying of the thermostat: its quirk (read-only summary), its state, its alerts and its actions, or the action to add a quirk.
 * Every text (names, labels, alerts, values) is drawn as text. The state and the severity are words, not only colors.
 */
export class QuirkCard extends LitElement {
  static override styles = css`
    :host {
      display: block;
      margin: 8px 0;
      padding: 12px;
      border: 1px solid var(--divider-color);
      border-radius: 8px;
      color: var(--primary-text-color);
    }
    .alert {
      margin: 4px 0;
    }
    .alert.error,
    .alert.critical {
      color: var(--error-color);
    }
    .alert.warning {
      color: var(--warning-color);
    }
  `;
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

  private emit(name: "card-add" | "card-edit" | "card-delete"): void {
    this.dispatchEvent(new CustomEvent<CardDetail>(name, { detail: { underlying: this.underlying }, bubbles: true, composed: true }));
  }

  private closeConfirmation(): void {
    this._confirming = false;
    // The focus goes back to the control that opened the confirmation.
    void this.updateComplete.then(() => this.shadowRoot?.querySelector<HTMLElement>(".delete")?.focus());
  }

  private renderSummary(quirk: QuirkInfo): TemplateResult {
    const roles = new Map((this.descriptor?.entities ?? []).map((role) => [role.key, role.label]));
    const options = new Map((this.descriptor?.options ?? []).map((option) => [option.key, option.label]));
    const entities = Object.entries(quirk.entities);
    const values = Object.entries(quirk.options);
    return html`<div class="summary">
      ${entities.length === 0 ? nothing : html`<div>${t("card.entities")}</div><ul>${entities.map(([key, value]) => html`<li>${roles.get(key) ?? key}: ${value}</li>`)}</ul>`}
      ${values.length === 0 ? nothing : html`<div>${t("card.options")}</div><ul>${values.map(([key, value]) => html`<li>${options.get(key) ?? key}: ${String(value)}</li>`)}</ul>`}
    </div>`;
  }

  private renderAlerts(): TemplateResult | typeof nothing {
    if (this.alerts.length === 0) {
      return nothing;
    }
    return html`<div class="alerts">
      ${this.alerts.map((alert) => {
        const severity = alert.severity.toLowerCase();
        const label = t(`alert.${severity}` as never) as string;
        return html`<div class="alert ${severity}" role="status"><strong>${label === `alert.${severity}` ? severity : label}: ${alert.title}</strong><div>${alert.description}</div></div>`;
      })}
    </div>`;
  }

  protected override render(): TemplateResult {
    const header = html`<strong>${t("card.underlying", { underlying: this.underlying })}</strong>`;
    if (this.quirk === null) {
      return html`${header}
        <div>${t("card.no_quirk")}</div>
        ${this.detectedTitle === "" ? nothing : html`<div class="detected">${t("card.detected", { quirk: this.detectedTitle })}</div>`}
        ${this.alerts.length === 0 ? nothing : this.renderAlerts()}
        ${this.canAdd ? html`<button type="button" class="add" ?disabled=${this.busy} @click=${() => this.emit("card-add")}>${t("action.add")}</button>` : nothing}`;
    }
    const state = this.state === undefined ? "" : (t(`state.${this.state}` as never) as string);
    return html`${header}
      <div class="quirk">${this.quirk.title}</div>
      ${this.state === undefined ? nothing : html`<div class="state">${t("state.label", { state })}</div>`}
      ${this.renderAlerts()} ${this.renderSummary(this.quirk)}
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
        <button type="button" class="edit" ?disabled=${this.busy} @click=${() => this.emit("card-edit")}>${t("action.edit")}</button>
        <button type="button" class="delete" ?disabled=${this.busy} @click=${() => (this._confirming = true)}>${t("action.delete")}</button>
      </div>`;
  }
}

if (customElements.get("vtherm-quirks-card") === undefined) {
  customElements.define("vtherm-quirks-card", QuirkCard);
}
