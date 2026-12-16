// @vitest-environment happy-dom
import { createFakeHass } from "@vtherm/dashboard-sdk/testing";
import { describe, expect, it } from "vitest";
import { ApiError, createQuirk, deleteQuirk, describeQuirks, getCandidates, getStatus, getThermostat, updateQuirk } from "../src/api";
import { FakeServer } from "./server";

describe("the client of the commands", () => {
  it("sends the right type and fields for each command", async () => {
    const hass = createFakeHass();
    const server = new FakeServer(hass);
    await getThermostat(hass, "e1");
    await getCandidates(hass, "e1");
    await getStatus(hass, "e1", "fr");
    await describeQuirks(hass, "e1", "de");
    await createQuirk(hass, "e1", "climate.a", "sonoff_trv_zbt", { entities: { a: "number.a" }, options: { b: 1 } }, "r0");
    await updateQuirk(hass, "e1", "climate.a", { entities: {}, options: {} }, "r1");
    await deleteQuirk(hass, "e1", "climate.a", "r2");
    expect(server.calls).toEqual([
      { type: "vtherm_quirks/thermostat", vtherm_id: "e1" },
      { type: "vtherm_quirks/candidates", vtherm_id: "e1" },
      { type: "vtherm_quirks/status", vtherm_id: "e1", language: "fr" },
      { type: "vtherm_quirks/describe", vtherm_id: "e1", language: "de" },
      { type: "vtherm_quirks/create", vtherm_id: "e1", underlying: "climate.a", quirk: "sonoff_trv_zbt", entities: { a: "number.a" }, options: { b: 1 }, revision: "r0" },
      { type: "vtherm_quirks/update", vtherm_id: "e1", underlying: "climate.a", revision: "r1", entities: {}, options: {} },
      { type: "vtherm_quirks/delete", vtherm_id: "e1", underlying: "climate.a", revision: "r2" },
    ]);
  });

  it("keeps the errors map of a refused write", async () => {
    const hass = createFakeHass();
    const server = new FakeServer(hass);
    server.overrides["vtherm_quirks/update"] = () => ({ saved: false, changed: false, reload_scheduled: false, errors: { delta: "invalid" }, thermostat: server.thermostat });
    const result = await updateQuirk(hass, "e1", "climate.one", { entities: {}, options: {} }, "r");
    expect(result.saved).toBe(false);
    expect(result.errors).toEqual({ delta: "invalid" });
  });

  it("gives the code of an error frame, and unknown for any other failure", async () => {
    const hass = createFakeHass();
    const server = new FakeServer(hass);
    server.failAll = "stale_revision";
    await expect(getThermostat(hass, "e1")).rejects.toMatchObject({ name: "ApiError", code: "stale_revision" });
    hass.setWebSocketHandler(() => {
      throw new Error("offline");
    });
    const error = await getThermostat(hass, "e1").catch((caught: unknown) => caught);
    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).code).toBe("unknown");
  });
});
