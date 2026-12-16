import type { Hass } from "@vtherm/dashboard-sdk";
import { LitElement, css, html, nothing } from "lit";
import type { PropertyValues, TemplateResult } from "lit";
import { ApiError, createQuirk, deleteQuirk, describeQuirks, getCandidates, getStatus, getThermostat, updateQuirk } from "./api";
import type { Candidates, QuirkDescriptor, Status, Thermostat, WriteResult } from "./api";
import { alert, button, card, haStyles, redrawWhenHaReady } from "./ha";
import type { CardDetail } from "./quirk-card";
import { renderStatusAlerts } from "./quirk-card";
import type { FormSaveDetail } from "./quirk-form";
import "./quirk-form";
import { t } from "./translations";

/** How often the status is read while the section is visible, and after a write, in milliseconds. */
export const POLL_MS = 10_000;
export const FAST_POLL_MS = 2_000;
export const FAST_POLL_LIMIT_MS = 30_000;

interface Editing {
  underlying: string;
  mode: "create" | "edit";
}

/** The codes after which the section reads again because the configuration changed elsewhere. */
const CHANGED_ELSEWHERE = new Set(["stale_revision", "already_configured", "quirk_not_configured", "entry_removed"]);

/**
 * The section "Quirks" of the configuration of a thermostat: one card with a block per underlying, with the form to create or edit a
 * quirk. It never reads or writes the draft of the thermostat. The language is read from `hass.language`.
 */
export class QuirksSection extends LitElement {
  static override styles = [
    haStyles,
    css`
      :host {
        display: block;
        padding: 16px;
        color: var(--primary-text-color);
      }
      .underlying {
        padding: 16px 0;
      }
      .underlying:first-of-type {
        padding-top: 8px;
      }
      .underlying + .underlying {
        border-top: 1px solid var(--divider-color);
      }
      .underlying:last-child {
        padding-bottom: 0;
      }
      .underlying-title {
        margin-bottom: 8px;
        font-weight: 500;
      }
    `,
  ];
  static override properties = {
    hass: { attribute: false },
    thermostatId: { type: String },
    _phase: { state: true },
    _errorCode: { state: true },
    _thermostat: { state: true },
    _descriptors: { state: true },
    _candidates: { state: true },
    _status: { state: true },
    _stale: { state: true },
    _notice: { state: true },
    _editing: { state: true },
    _formErrors: { state: true },
    _formMessage: { state: true },
    _busy: { state: true },
  };
  declare hass: Hass | undefined;
  declare thermostatId: string;
  declare _phase: "loading" | "error" | "ready";
  declare _errorCode: string;
  declare _thermostat: Thermostat | null;
  declare _descriptors: QuirkDescriptor[];
  declare _candidates: Candidates | null;
  declare _status: Status | null;
  declare _stale: boolean;
  declare _notice: string;
  declare _editing: Editing | null;
  declare _formErrors: Record<string, string>;
  declare _formMessage: string;
  declare _busy: boolean;

  private language = "";
  private loadedFor = "";
  private timer: ReturnType<typeof setTimeout> | undefined;
  private refreshing = false;
  private fastUntil = 0;
  private fastUnderlying = "";
  private connected = false;

  constructor() {
    super();
    this.thermostatId = "";
    this._phase = "loading";
    this._errorCode = "";
    this._thermostat = null;
    this._descriptors = [];
    this._candidates = null;
    this._status = null;
    this._stale = false;
    this._notice = "";
    this._editing = null;
    this._formErrors = {};
    this._formMessage = "";
    this._busy = false;
  }

  override connectedCallback(): void {
    super.connectedCallback();
    this.connected = true;
    redrawWhenHaReady(this);
    if (this._phase === "ready") {
      this.schedule();
    }
  }

  override disconnectedCallback(): void {
    super.disconnectedCallback();
    this.connected = false;
    this.stopPolling();
  }

  protected override willUpdate(changed: PropertyValues): void {
    if (this.hass === undefined || this.thermostatId === "") {
      return;
    }
    if (this.loadedFor !== this.thermostatId) {
      this.loadedFor = this.thermostatId;
      void this.load();
    } else if (changed.has("hass") && this._phase === "ready" && this.hass.language !== this.language) {
      void this.reloadTexts();
    }
  }

  // ------------------------------------------------------------------
  // Reading
  // ------------------------------------------------------------------
  /** Read the thermostat, the descriptors, the discovery and the status. */
  async load(): Promise<void> {
    const hass = this.hass;
    if (hass === undefined) {
      return;
    }
    const id = this.thermostatId;
    this.stopPolling();
    this._phase = "loading";
    this._thermostat = null;
    this._editing = null;
    this.language = hass.language;
    try {
      const thermostat = await getThermostat(hass, id);
      let descriptors: QuirkDescriptor[] = [];
      let candidates: Candidates | null = null;
      let status: Status | null = null;
      if (thermostat.eligible) {
        [descriptors, status] = await Promise.all([describeQuirks(hass, id, this.language), getStatus(hass, id, this.language)]);
        // The discovery shows the detected quirk. It is useful, not needed: a failure leaves the cards without it.
        candidates = await getCandidates(hass, id).catch(() => null);
      }
      if (id !== this.thermostatId) {
        return;
      }
      this._thermostat = thermostat;
      this._descriptors = descriptors;
      this._candidates = candidates;
      this._status = status;
      this._stale = false;
      this._phase = "ready";
      this.schedule();
    } catch (error) {
      if (id !== this.thermostatId) {
        return;
      }
      this._errorCode = error instanceof ApiError ? error.code : "unknown";
      this._phase = "error";
    }
  }

  /** The language changed: the texts that come from the server are asked again. */
  private async reloadTexts(): Promise<void> {
    const hass = this.hass;
    if (hass === undefined) {
      return;
    }
    const language = hass.language;
    this.language = language;
    try {
      const [descriptors, status] = await Promise.all([describeQuirks(hass, this.thermostatId, language), getStatus(hass, this.thermostatId, language)]);
      if (language === this.language) {
        this._descriptors = descriptors;
        this._status = status;
        this._stale = false;
      }
    } catch {
      this._stale = true;
    }
  }

  /** Read the status again. One request at a time; a failure keeps the last data and says so. */
  async refresh(): Promise<void> {
    const hass = this.hass;
    if (hass === undefined || this.refreshing || this._phase !== "ready" || this._thermostat === null || !this._thermostat.eligible) {
      return;
    }
    this.refreshing = true;
    try {
      this._status = await getStatus(hass, this.thermostatId, this.language);
      this._stale = false;
      if (this.fastUnderlying !== "" && this._status.quirks.find((quirk) => quirk.underlying === this.fastUnderlying)?.state !== "not_started") {
        this.fastUntil = 0;
      }
    } catch {
      this._stale = true;
    } finally {
      this.refreshing = false;
    }
  }

  private stopPolling(): void {
    if (this.timer !== undefined) {
      clearTimeout(this.timer);
      this.timer = undefined;
    }
  }

  /** The next read: every 10 seconds, every 2 seconds for 30 seconds after a write. Nothing while the page is hidden or the element removed. */
  private schedule(): void {
    this.stopPolling();
    if (!this.connected) {
      return;
    }
    const delay = Date.now() < this.fastUntil ? FAST_POLL_MS : POLL_MS;
    this.timer = setTimeout(() => {
      const next = (): void => this.schedule();
      if (typeof document !== "undefined" && document.visibilityState === "hidden") {
        next();
        return;
      }
      void this.refresh().then(next, next);
    }, delay);
  }

  /** Read faster for a while: the thermostat restarts its quirks after a write. */
  private pollFast(underlying: string): void {
    this.fastUntil = Date.now() + FAST_POLL_LIMIT_MS;
    this.fastUnderlying = underlying;
    this.schedule();
  }

  // ------------------------------------------------------------------
  // Writing
  // ------------------------------------------------------------------
  private applyWrite(result: WriteResult, underlying: string): void {
    this._thermostat = result.thermostat;
    this._editing = null;
    this._formErrors = {};
    this._formMessage = "";
    this._notice = "";
    this.pollFast(underlying);
    void this.refresh();
  }

  /** The configuration changed elsewhere: read it again, tell the user, close the form. */
  private async changedElsewhere(): Promise<void> {
    this._editing = null;
    this._notice = t("notice.changed");
    if (this.hass !== undefined) {
      try {
        this._thermostat = await getThermostat(this.hass, this.thermostatId);
        void this.refresh();
      } catch {
        this._stale = true;
      }
    }
  }

  private async write(underlying: string, action: () => Promise<WriteResult>): Promise<void> {
    this._busy = true;
    this._formErrors = {};
    this._formMessage = "";
    try {
      const result = await action();
      if (!result.saved) {
        this._formErrors = result.errors ?? {};
        this._thermostat = result.thermostat;
        return;
      }
      this.applyWrite(result, underlying);
    } catch (error) {
      const code = error instanceof ApiError ? error.code : "unknown";
      if (CHANGED_ELSEWHERE.has(code)) {
        await this.changedElsewhere();
      } else {
        // The form stays open with what the user typed.
        this._formMessage = code === "unauthorized" ? t("error.unauthorized") : t("error.save", { code });
      }
    } finally {
      this._busy = false;
    }
  }

  private save(detail: FormSaveDetail): void {
    const hass = this.hass;
    const editing = this._editing;
    const thermostat = this._thermostat;
    if (hass === undefined || editing === null || thermostat === null) {
      return;
    }
    const input = { entities: detail.entities, options: detail.options };
    void this.write(editing.underlying, () =>
      editing.mode === "create"
        ? createQuirk(hass, this.thermostatId, editing.underlying, detail.quirk, input, thermostat.revision)
        : updateQuirk(hass, this.thermostatId, editing.underlying, input, thermostat.revision),
    );
  }

  private removeQuirk(underlying: string): void {
    const hass = this.hass;
    const thermostat = this._thermostat;
    if (hass === undefined || thermostat === null) {
      return;
    }
    void this.write(underlying, () => deleteQuirk(hass, this.thermostatId, underlying, thermostat.revision));
  }

  private open(underlying: string, mode: "create" | "edit"): void {
    this._formErrors = {};
    this._formMessage = "";
    this._notice = "";
    this._editing = { underlying, mode };
  }

  // ------------------------------------------------------------------
  // Drawing
  // ------------------------------------------------------------------
  private renderError(): TemplateResult {
    const key = `error.${this._errorCode}`;
    const known = ["unauthorized", "service_unavailable", "thermostat_not_found"].includes(this._errorCode);
    const text = known ? (t(key as never) as string) : t("error.read", { code: this._errorCode });
    return html`${alert("error", text)}
      ${this._errorCode === "unauthorized" ? nothing : button(t("retry"), { className: "retry", onClick: () => void this.load() })}`;
  }

  private renderUnderlying(thermostat: Thermostat, entry: Thermostat["underlyings"][number]): TemplateResult {
    const underlying = entry.underlying;
    const detected = this._candidates?.underlyings.find((item) => item.underlying === underlying)?.detected ?? null;
    if (this._editing?.underlying === underlying) {
      const candidates = this._candidates?.underlyings.find((item) => item.underlying === underlying)?.quirks ?? [];
      return html`<div class="underlying editing">
        <div class="underlying-title">${t("card.underlying", { underlying })}</div>
        <vtherm-quirks-form
          .hass=${this.hass}
          .mode=${this._editing.mode}
          .underlying=${underlying}
          .descriptors=${this._descriptors}
          .candidates=${candidates}
          .detected=${detected}
          .stored=${entry.quirk}
          .errors=${this._formErrors}
          .message=${this._formMessage}
          ?busy=${this._busy}
          @form-save=${(event: CustomEvent<FormSaveDetail>) => this.save(event.detail)}
          @form-cancel=${() => {
            this._editing = null;
          }}
        ></vtherm-quirks-form></div>`;
    }
    const alerts = (this._status?.alerts ?? []).filter((alert) => alert.underlying === underlying);
    const state = this._status?.quirks.find((quirk) => quirk.underlying === underlying)?.state;
    const detectedTitle = detected === null ? "" : (this._descriptors.find((descriptor) => descriptor.quirk === detected)?.title ?? detected);
    return html`<div class="underlying"><vtherm-quirks-card
      .underlying=${underlying}
      .quirk=${entry.quirk}
      .descriptor=${this._descriptors.find((descriptor) => descriptor.quirk === entry.quirk?.quirk)}
      .state=${state}
      .alerts=${alerts}
      .detectedTitle=${detectedTitle}
      .canAdd=${thermostat.eligible}
      ?busy=${this._busy}
      @card-add=${(event: CustomEvent<CardDetail>) => this.open(event.detail.underlying, "create")}
      @card-edit=${(event: CustomEvent<CardDetail>) => this.open(event.detail.underlying, "edit")}
      @card-delete=${(event: CustomEvent<CardDetail>) => this.removeQuirk(event.detail.underlying)}
    ></vtherm-quirks-card></div>`;
  }

  private renderBody(): TemplateResult {
    if (this._phase === "loading") {
      return html`<p role="status">${t("loading")}</p>`;
    }
    if (this._phase === "error" || this._thermostat === null) {
      return this.renderError();
    }
    const thermostat = this._thermostat;
    if (!thermostat.eligible) {
      return html`<p>${t("not_eligible")}</p>`;
    }
    const known = new Set(thermostat.underlyings.map((entry) => entry.underlying));
    const general = (this._status?.alerts ?? []).filter((item) => item.underlying === null || !known.has(item.underlying));
    return html`${this._stale ? alert("warning", t("notice.stale"), "notice") : nothing}
      ${this._notice === "" ? nothing : alert("info", this._notice, "notice")} ${renderStatusAlerts(general)}
      ${thermostat.underlyings.map((entry) => this.renderUnderlying(thermostat, entry))}`;
  }

  protected override render(): TemplateResult {
    return card(t("tab.title"), this.renderBody());
  }
}

if (customElements.get("vtherm-quirks-section") === undefined) {
  customElements.define("vtherm-quirks-section", QuirksSection);
}
