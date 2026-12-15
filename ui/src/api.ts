import type { Hass } from "@vtherm/dashboard-sdk";

/** The error codes of the commands `vtherm_quirks/...`. Home Assistant can add its own (`invalid_format`, `unauthorized`...). */
export type ErrorCode =
  | "unauthorized"
  | "service_unavailable"
  | "thermostat_not_found"
  | "not_eligible"
  | "quirk_not_compatible"
  | "underlying_not_found"
  | "already_configured"
  | "quirk_not_configured"
  | "stale_revision"
  | "entry_removed"
  | "invalid_format"
  | "unknown";

/** A command that the server refused or that failed. */
export class ApiError extends Error {
  readonly code: ErrorCode;

  constructor(code: ErrorCode, message?: string) {
    super(message ?? code);
    this.name = "ApiError";
    this.code = code;
  }
}

export interface QuirkInfo {
  quirk: string;
  title: string;
  entities: Record<string, string>;
  options: Record<string, unknown>;
}

export interface UnderlyingState {
  underlying: string;
  quirk: QuirkInfo | null;
}

export interface Thermostat {
  vtherm_id: string;
  name: string;
  type: string;
  eligible: boolean;
  entry_id: string | null;
  revision: string;
  underlyings: UnderlyingState[];
}

export interface RoleDescriptor {
  key: string;
  domains: string[];
  required: boolean;
  label: string;
  description: string;
}

interface OptionBase {
  key: string;
  required: boolean;
  default: unknown;
  label: string;
  description: string;
}

export type OptionDescriptor =
  | (OptionBase & { type: "boolean" })
  | (OptionBase & { type: "number"; min: number | null; max: number | null; step: number | "any" | null; unit: string | null; mode: "slider" | "box" | null })
  | (OptionBase & { type: "select"; choices: { value: string; label: string }[] })
  | (OptionBase & { type: "unsupported" });

export interface QuirkDescriptor {
  quirk: string;
  title: string;
  component: string | null;
  entities: RoleDescriptor[];
  options: OptionDescriptor[];
}

export interface CandidateQuirk {
  quirk: string;
  title: string;
  detected: boolean;
  entities: Record<string, string | null>;
}

export interface Candidates {
  vtherm_id: string;
  eligible: boolean;
  underlyings: { underlying: string; detected: string | null; quirks: CandidateQuirk[] }[];
}

export type QuirkState = "running" | "not_started" | "not_configured" | "ignored";

export interface Alert {
  id: string;
  key: string;
  severity: string;
  underlying: string | null;
  title: string;
  description: string;
}

export interface Status {
  vtherm_id: string;
  started: boolean;
  quirks: { underlying: string; state: QuirkState }[];
  alerts: Alert[];
}

export interface WriteResult {
  saved: boolean;
  changed: boolean;
  reload_scheduled: boolean;
  errors?: Record<string, string>;
  thermostat: Thermostat;
}

export interface QuirkInput {
  entities: Record<string, string>;
  options: Record<string, unknown>;
}

/** Call a command. A refusal of the server (`{ code, message }`) or any other failure is an `ApiError`. */
async function call<Result>(hass: Hass, command: string, fields: Record<string, unknown> = {}): Promise<Result> {
  try {
    return await hass.callWS<Result>({ type: `vtherm_quirks/${command}`, ...fields });
  } catch (error) {
    const code = (error as { code?: unknown } | null)?.code;
    throw new ApiError(typeof code === "string" ? (code as ErrorCode) : "unknown", error instanceof Error ? error.message : undefined);
  }
}

/** Fields of a request that carry the language, only when there is one. */
function withLanguage(language: string | undefined): Record<string, unknown> {
  return language === undefined || language === "" ? {} : { language };
}

export const getThermostat = (hass: Hass, vthermId: string, language?: string): Promise<Thermostat> => call(hass, "thermostat", { vtherm_id: vthermId, ...withLanguage(language) });

export const getCandidates = (hass: Hass, vthermId: string, language?: string): Promise<Candidates> => call(hass, "candidates", { vtherm_id: vthermId, ...withLanguage(language) });

export const getStatus = (hass: Hass, vthermId: string, language?: string): Promise<Status> => call(hass, "status", { vtherm_id: vthermId, ...withLanguage(language) });

export async function describeQuirks(hass: Hass, vthermId: string, language?: string): Promise<QuirkDescriptor[]> {
  const answer = await call<{ quirks: QuirkDescriptor[] }>(hass, "describe", { vtherm_id: vthermId, ...withLanguage(language) });
  return answer.quirks;
}

export const createQuirk = (hass: Hass, vthermId: string, underlying: string, quirk: string, input: QuirkInput, revision?: string): Promise<WriteResult> =>
  call(hass, "create", { vtherm_id: vthermId, underlying, quirk, entities: input.entities, options: input.options, ...(revision === undefined ? {} : { revision }) });

export const updateQuirk = (hass: Hass, vthermId: string, underlying: string, input: QuirkInput, revision: string): Promise<WriteResult> =>
  call(hass, "update", { vtherm_id: vthermId, underlying, revision, entities: input.entities, options: input.options });

export const deleteQuirk = (hass: Hass, vthermId: string, underlying: string, revision: string): Promise<WriteResult> => call(hass, "delete", { vtherm_id: vthermId, underlying, revision });
