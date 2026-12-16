import { ensureHaControls } from "@vtherm/dashboard-sdk";
import { css, html, nothing } from "lit";
import type { ReactiveElement, TemplateResult } from "lit";

/**
 * The components of Home Assistant that the section draws (`ha-card`, `ha-button`, `ha-alert`), each with a plain fallback styled by
 * the variables of the theme, drawn when Home Assistant does not define the component. Every text is drawn as text.
 */

/** The type of a `ha-alert`. */
export type AlertType = "error" | "warning" | "info" | "success";

/** How a button looks: the main action is filled, the others are plain. */
export interface ButtonOptions {
  /** The class of the control, which the tests and the focus use. */
  readonly className: string;
  readonly appearance?: "filled" | "plain";
  readonly variant?: "brand" | "danger";
  readonly size?: "small";
  readonly disabled?: boolean;
  /** The slot of the button inside its parent, such as the footer of a dialog. */
  readonly slot?: string;
  /** The control that a dialog of Home Assistant focuses when it opens. */
  readonly autofocus?: boolean;
  readonly onClick: () => void;
}

const defined = (tag: string): boolean => customElements.get(tag) !== undefined;

/** Draw the element again once the components of Home Assistant are loaded, or once the loader gives up. */
export function redrawWhenHaReady(element: ReactiveElement): void {
  void ensureHaControls().then(
    () => element.requestUpdate(),
    () => undefined,
  );
}

/**
 * Give the focus to a control once it is drawn: `ha-button` forwards the focus to the button inside it, which does not exist before
 * its first rendering.
 */
export function focusWhenDrawn(control: (HTMLElement & { updateComplete?: Promise<unknown> }) | null | undefined): void {
  if (control === null || control === undefined) {
    return;
  }
  void Promise.resolve(control.updateComplete).then(() => {
    try {
      control.focus();
    } catch {
      // Not drawn yet: the control keeps no focus rather than breaking the page.
    }
  });
}

/** A `ha-button`, or a plain button with the same text and class. */
export function button(label: string, options: ButtonOptions): TemplateResult {
  const appearance = options.appearance ?? "plain";
  if (defined("ha-button")) {
    return html`<ha-button
      class=${options.className}
      slot=${options.slot ?? nothing}
      ?autofocus=${options.autofocus === true}
      .appearance=${appearance}
      variant=${options.variant ?? nothing}
      size=${options.size ?? nothing}
      .disabled=${options.disabled === true}
      @click=${options.onClick}
      >${label}</ha-button
    >`;
  }
  // fallback: ha-button is not defined.
  return html`<button
    type="button"
    class=${options.className}
    slot=${options.slot ?? nothing}
    ?autofocus=${options.autofocus === true}
    data-appearance=${appearance}
    data-variant=${options.variant ?? nothing}
    ?disabled=${options.disabled === true}
    @click=${options.onClick}
  >
    ${label}
  </button>`;
}

/** The type of the alert of a severity of the server: `error` and `critical` are errors, `warning` a warning, the rest information. */
export function alertType(severity: string): AlertType {
  const value = severity.toLowerCase();
  if (value === "error" || value === "critical") {
    return "error";
  }
  return value === "warning" ? "warning" : "info";
}

/** A `ha-alert`, or a plain block with the same content and a role. */
export function alert(type: AlertType, content: unknown, className = ""): TemplateResult {
  if (defined("ha-alert")) {
    return html`<ha-alert class=${className || nothing} .alertType=${type}>${content}</ha-alert>`;
  }
  // fallback: ha-alert is not defined.
  return html`<div class="fallback-alert ${type} ${className}" role=${type === "error" ? "alert" : "status"}>${content}</div>`;
}

/** A `ha-card` with its header, or a plain card with the title as a heading. */
export function card(title: string, content: unknown): TemplateResult {
  if (defined("ha-card")) {
    return html`<ha-card .header=${title}><div class="card-content">${content}</div></ha-card>`;
  }
  // fallback: ha-card is not defined.
  return html`<div class="card">
    <h2 class="card-title">${title}</h2>
    <div class="card-content">${content}</div>
  </div>`;
}

/** The styles of the fallbacks and of the layout of a card, as the native tabs of the dashboard draw them. */
export const haStyles = css`
  ha-card,
  .card {
    display: block;
    max-width: 1240px;
  }
  .card-content {
    padding: 0 16px 16px;
  }
  .card {
    color: var(--primary-text-color);
    background: var(--ha-card-background, var(--card-background-color));
    border: 1px solid var(--divider-color);
    border-radius: var(--ha-card-border-radius, 12px);
  }
  .card-title {
    margin: 0;
    padding: 24px 16px 16px;
    font-size: var(--ha-font-size-2xl, 24px);
    font-weight: 400;
  }
  ha-alert,
  .fallback-alert {
    display: block;
    margin: 8px 0;
  }
  .fallback-alert {
    padding: 8px 12px;
    border-left: 4px solid var(--info-color);
    border-radius: 4px;
  }
  .fallback-alert.warning {
    border-left-color: var(--warning-color);
  }
  .fallback-alert.error {
    border-left-color: var(--error-color);
  }
  .fallback-alert.success {
    border-left-color: var(--success-color);
  }
  button[data-appearance] {
    padding: 6px 16px;
    font: inherit;
    color: var(--primary-color);
    background: none;
    border: 1px solid var(--divider-color);
    border-radius: var(--ha-card-border-radius, 12px);
    cursor: pointer;
  }
  button[data-appearance="filled"] {
    color: var(--text-primary-color);
    background: var(--primary-color);
    border-color: var(--primary-color);
  }
  button[data-variant="danger"] {
    color: var(--error-color);
  }
  button[data-appearance="filled"][data-variant="danger"] {
    color: var(--text-primary-color);
    background: var(--error-color);
    border-color: var(--error-color);
  }
  button[data-appearance]:disabled {
    cursor: default;
    opacity: 0.5;
  }
  button[data-appearance]:focus-visible {
    outline: 2px solid var(--primary-color);
    outline-offset: 2px;
  }
`;
