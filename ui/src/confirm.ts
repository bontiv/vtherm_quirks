import { LitElement, css, html } from "lit";
import type { TemplateResult } from "lit";
import { t } from "./translations";

/**
 * The confirmation of a delete. It takes the focus when it opens (on Cancel, the safe action) and sends `confirm` or `cancel`; the
 * element that opened it gives the focus back to its own control when it closes. The texts are drawn as text.
 */
export class QuirkConfirm extends LitElement {
  static override styles = css`
    :host {
      display: block;
      margin: 8px 0;
      padding: 8px;
      border: 1px solid var(--divider-color);
      color: var(--primary-text-color);
    }
  `;
  static override properties = { quirk: { type: String }, underlying: { type: String } };
  declare quirk: string;
  declare underlying: string;

  constructor() {
    super();
    this.quirk = "";
    this.underlying = "";
  }

  override firstUpdated(): void {
    this.shadowRoot?.querySelector<HTMLElement>(".cancel")?.focus();
  }

  private send(name: "confirm" | "cancel"): void {
    this.dispatchEvent(new CustomEvent(name, { bubbles: true, composed: true }));
  }

  protected override render(): TemplateResult {
    return html`<div role="alertdialog" aria-modal="false" aria-labelledby="title" aria-describedby="text" @keydown=${(event: KeyboardEvent) => event.key === "Escape" && this.send("cancel")}>
      <strong id="title">${t("delete.title")}</strong>
      <p id="text">${t("delete.text", { quirk: this.quirk, underlying: this.underlying })}</p>
      <button type="button" class="cancel" @click=${() => this.send("cancel")}>${t("action.cancel")}</button>
      <button type="button" class="confirm" @click=${() => this.send("confirm")}>${t("delete.confirm")}</button>
    </div>`;
  }
}

if (customElements.get("vtherm-quirks-confirm") === undefined) {
  customElements.define("vtherm-quirks-confirm", QuirkConfirm);
}
