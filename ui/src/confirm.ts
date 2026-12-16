import { LitElement, css, html } from "lit";
import type { TemplateResult } from "lit";
import { button, focusWhenDrawn, haStyles, redrawWhenHaReady } from "./ha";
import { t } from "./translations";

const defined = (tag: string): boolean => customElements.get(tag) !== undefined;

/**
 * The confirmation of a delete: a `ha-dialog`, or a panel inside the card when Home Assistant does not define it. It takes the focus
 * when it opens (on Cancel, the safe action) and sends `confirm` or `cancel` once; closing the dialog any other way (Escape, a click
 * outside) cancels. The element that opened it gives the focus back to its own control when it closes. The texts are drawn as text.
 */
export class QuirkConfirm extends LitElement {
  static override styles = [
    haStyles,
    css`
      :host {
        display: block;
        color: var(--primary-text-color);
      }
      .panel {
        margin: 8px 0;
        padding: 12px 16px;
        border: 1px solid var(--divider-color);
        border-radius: var(--ha-card-border-radius, 12px);
      }
      .panel-actions {
        display: flex;
        justify-content: flex-end;
        gap: 8px;
      }
    `,
  ];
  static override properties = { quirk: { type: String }, underlying: { type: String } };
  declare quirk: string;
  declare underlying: string;
  private sent = false;

  constructor() {
    super();
    this.quirk = "";
    this.underlying = "";
  }

  override connectedCallback(): void {
    super.connectedCallback();
    redrawWhenHaReady(this);
  }

  override firstUpdated(): void {
    this.focusCancel();
    // The dialog of Home Assistant moves the focus when it opens: give it to Cancel again once it is shown.
    requestAnimationFrame(() => this.focusCancel());
  }

  private focusCancel(): void {
    if (!this.sent) {
      focusWhenDrawn(this.shadowRoot?.querySelector<HTMLElement>(".cancel"));
    }
  }

  private send(name: "confirm" | "cancel"): void {
    if (this.sent) {
      return;
    }
    this.sent = true;
    this.dispatchEvent(new CustomEvent(name, { bubbles: true, composed: true }));
  }

  /** The actions. In a dialog they take the slots of the actions, which `ha-dialog-footer` and an older `ha-dialog` both have. */
  private actions(slotted: boolean): TemplateResult {
    return html`${button(t("action.cancel"), { className: "cancel", autofocus: true, ...(slotted ? { slot: "secondaryAction" } : {}), onClick: () => this.send("cancel") })}
    ${button(t("delete.confirm"), { className: "confirm", appearance: "filled", variant: "danger", ...(slotted ? { slot: "primaryAction" } : {}), onClick: () => this.send("confirm") })}`;
  }

  protected override render(): TemplateResult {
    const title = t("delete.title");
    const text = html`<p id="text">${t("delete.text", { quirk: this.quirk, underlying: this.underlying })}</p>`;
    if (defined("ha-dialog")) {
      // Home Assistant 2026 puts the actions in ha-dialog-footer; older versions take them directly in the dialog.
      const footer = defined("ha-dialog-footer");
      return html`<ha-dialog
        .open=${true}
        header-title=${title}
        .heading=${title}
        @closed=${(event: Event) => {
          if (event.target === event.currentTarget) {
            this.send("cancel");
          }
        }}
      >
        ${text} ${footer ? html`<ha-dialog-footer slot="footer">${this.actions(true)}</ha-dialog-footer>` : this.actions(true)}
      </ha-dialog>`;
    }
    // fallback: ha-dialog is not defined.
    return html`<div
      class="panel"
      role="alertdialog"
      aria-modal="false"
      aria-labelledby="title"
      aria-describedby="text"
      @keydown=${(event: KeyboardEvent) => event.key === "Escape" && this.send("cancel")}
    >
      <strong id="title">${title}</strong>
      ${text}
      <div class="panel-actions">${this.actions(false)}</div>
    </div>`;
  }
}

if (customElements.get("vtherm-quirks-confirm") === undefined) {
  customElements.define("vtherm-quirks-confirm", QuirkConfirm);
}
