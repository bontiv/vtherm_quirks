# Design

## Context

Issue #14 asks for the MOES BRT-100-TRV, a Tuya TS0601 valve (manufacturer `_TZE200_b6wax7g0`). The author supplied an extract of his Home Assistant setup (scripts, templates, test notes). It is untrusted data: it was used to find the behaviors to cover, not copied.

Facts, from [Zigbee2MQTT](https://www.zigbee2mqtt.io/devices/BRT-100-TRV.html) and from the author (answers of 16 December 2026, on his 2 valves):

- Identity of both valves: manufacturer `Moes`, model `Thermostatic radiator valve`, model id `BRT-100-TRV`, Zigbee model `TS0601`, Zigbee manufacturer `_TZE200_b6wax7g0`, hardware 1, Zigbee module 1.0.3, MCU module 2.0.1. The fingerprint is confirmed on both.
- Zigbee2MQTT 2.14.4-1 only, no ZHA.
- The climate entity exposes `heat` only (`hvac_modes: [heat]`). `off` does not exist.
- Attributes of the climate entity: `min_temp` 0, `max_temp` 35, `target_temp_step` 1, `preset_modes` `none`, `programming`, `manual`, `temporary_manual`, `holiday`, `supported_features` 401, current preset `manual`. The limits set on the valves are 5 to 22 °C (user setting, not a property of the model).
- `manual` is a preset, needed for the valve to follow the setpoint. Nothing puts it back today.
- After a turn of the wheel the preset stays `manual` and never becomes `temporary_manual` (test: setpoint 19 to 20 °C, back to 19 °C 21 s later).
- `position` and `valve_state` are read only. The wheel changes the setpoint.
- A setpoint under the minimum temperature of the valve closes it.
- When VTherm is off, the author sends a fallback setpoint of 5 °C and keeps the mode `heat` and the preset `manual`, since the valve has no `off` mode.
- Zigbee2MQTT lists 3 manufacturers for this model. The author confirmed `_TZE200_b6wax7g0` on both of his valves.

Existing code: `quirks/_tuya_preset.py` (preset kept in line with the VTherm mode, 3 corrections, repair issue), used by `moes_trv601.py` and `tuya_tv02.py`. `tuya_tv02.py` also reads the last setpoint VTherm sent (`vtherm_over_climate` attribute) and writes it again.

## Goals / Non-Goals

**Goals:** keep `manual`; confirm the setpoint and send it again when missing; lower setpoint for "off".

**Non-Goals:** direct valve regulation; the 5 to 22 °C range (user preference); the 35 °C off-season setpoint (equivalent of the sleep mode of VTherm); data freshness, window contacts, start-up acknowledgement, global mode and send queue (supervision of the author's installation).

## Decisions

1. **Subclass `TuyaPresetQuirk`.** Target preset is `manual` while VTherm heats and also while VTherm is off (see 5). This reuses the hook, the state tracking, the 3 corrections and the repair issue. Alternative: a new base class. Rejected, nothing here needs it.
2. **No `keep_schedule` option.** The author needs `manual`. An option can be added later if a user asks.
3. **Setpoint confirmation in the quirk.** The expected value is the last setpoint VTherm sent, read as in `tuya_tv02._expected_setpoint`. After a delay, if the climate attribute `temperature` differs by more than a tolerance, send it again with `climate.set_temperature`, at most 3 times, then a repair issue. The delay, the tolerance and the repair are constants like `RESEND_DELAY`, not options. Alternative: a blocking wait in the hook, as the author's script does (30 s). Rejected, it would hold the VTherm command.
4. **Wheel changes are not corrected.** A setpoint that differs from the expected one with no write pending is a user action. Following it is the job of VTherm (Follow Device Changes in the author's setup). The quirk only resends a write that VTherm made. The preset stays `manual` after a wheel turn, so a wheel turn never triggers a preset correction.
5. **"Off" is a low setpoint, with `manual` kept.** The valve has no HVAC `off`, so VTherm off means a fallback setpoint (5 °C in the author's setup, a value VTherm sends, not the quirk) with mode `heat` and preset `manual` unchanged. The quirk keeps the preset `manual` in that state too, and confirms the fallback setpoint like any other. It never sets or changes the fallback value. This replaces the earlier default "impose nothing while VTherm is off". With the valve at its fallback it does not heat, so the quirk has no `trv_mode` concern when VTherm is off.
6. **Detection by model id, then by fingerprint.** `BRT-100-TRV` in the model or model id (confirmed on both valves), or `TS0601` with `_TZE200_b6wax7g0`. Same style as `tuya_tv02.match_device`.
7. **Zigbee2MQTT only.** Confirmed by the author (no ZHA). ZHA preset names differ (see `tuya_tv02`). Not supported until a ZHA user reports data.
8. **Scope `over_climate`, type `climate`,** as the other Tuya quirks.
9. **Compare setpoints at the step of the valve.** The valve has `target_temp_step` 1. A setpoint such as 19.5 °C may be reported rounded. The quirk compares the reported value with the expected one using a tolerance of at least half of the `target_temp_step` attribute of the climate entity, so a rounded value is not seen as missing and does not loop. The exact tolerance is fixed in the code with a test.

## Risks / Trade-offs

- **Two valves of one author.** The detection by model id may match the two other manufacturers that Zigbee2MQTT lists for the model, with unknown behavior. Both known valves share one fingerprint.
- **Mechanical closing is not proved.** Only the setpoint reported by Home Assistant is checked. A confirmed low setpoint does not prove that water stopped. The author confirms that his 5 °C fallback does not guarantee mechanical closing.
- **Resend and wheel.** A resend can overwrite a turn made just after VTherm wrote. The tolerance and the delay must keep this window short.
- **Rounding.** The step of 1 °C can make a half-degree setpoint differ from the reported one. Decision 9 covers it.
- **Author protections.** The author keeps his own protections during the tests. The quirk and his automations may both resend a setpoint. The 3-attempt limit bounds it.

## Migration Plan

New quirk, off by default. No migration. Rollback: remove the quirk from the VTherm.

## Open Questions

1. How do the model, model id and manufacturer show in the Home Assistant device registry? The author gave model `Thermostatic radiator valve` and model id `BRT-100-TRV` (HA and Zigbee2MQTT mixed). It is not known whether `_TZE200_b6wax7g0` is visible in the registry used by `match_device`, so the fingerprint branch is unverified. To check on the beta.
2. How do the 2 other manufacturers that Zigbee2MQTT lists behave? No data. Not blocking.
3. Does the author's valve report a rounded setpoint when VTherm sends a value that is not a whole degree? To check during the tests (decision 9).
