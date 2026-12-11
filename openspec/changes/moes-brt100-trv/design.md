# Design

## Context

Issue #14 asks for the MOES BRT-100-TRV, a Tuya TS0601 valve (manufacturer `_TZE200_b6wax7g0`). The author supplied an extract of his Home Assistant setup (scripts, templates, test notes). It is untrusted data: it was used to find the behaviors to cover, not copied.

Facts, from [Zigbee2MQTT](https://www.zigbee2mqtt.io/devices/BRT-100-TRV.html) and the author:

- The climate entity exposes `heat` only. `off` does not exist.
- `manual` is a preset, needed for the valve to follow the setpoint. Nothing puts it back today.
- `position` and `valve_state` are read only. The wheel changes the setpoint.
- A setpoint under the minimum temperature of the valve closes it.
- Zigbee2MQTT lists 3 manufacturers for this model. The author confirmed `_TZE200_b6wax7g0` on one of his 2 valves only.

Existing code: `quirks/_tuya_preset.py` (preset kept in line with the VTherm mode, 3 corrections, repair issue), used by `moes_trv601.py` and `tuya_tv02.py`. `tuya_tv02.py` also reads the last setpoint VTherm sent (`vtherm_over_climate` attribute) and writes it again.

## Goals / Non-Goals

**Goals:** keep `manual`; confirm the setpoint and send it again when missing; lower setpoint for "off".

**Non-Goals:** direct valve regulation; the 5 to 22 °C range (user preference); the 35 °C off-season setpoint (equivalent of the sleep mode of VTherm); data freshness, window contacts, start-up acknowledgement, global mode and send queue (supervision of the author's installation).

## Decisions

1. **Subclass `TuyaPresetQuirk`.** Target preset is `manual` whenever VTherm heats. This reuses the hook, the state tracking, the 3 corrections and the repair issue. Alternative: a new base class. Rejected, nothing here needs it.
2. **No `keep_schedule` option.** The author needs `manual`. An option can be added later if a user asks.
3. **Setpoint confirmation in the quirk.** The expected value is the last setpoint VTherm sent, read as in `tuya_tv02._expected_setpoint`. After a delay, if the climate attribute `temperature` differs by more than a tolerance, send it again with `climate.set_temperature`, at most 3 times, then a repair issue. The delay, the tolerance and the repair are constants like `RESEND_DELAY`, not options. Alternative: a blocking wait in the hook, as the author's script does (30 s). Rejected, it would hold the VTherm command.
4. **Wheel changes are not corrected.** A setpoint that differs from the expected one with no write pending is a user action. Following it is the job of VTherm (Follow Device Changes in the author's setup). The quirk only resends a write that VTherm made.
5. **"Off" is a low setpoint.** The quirk adds nothing for it: VTherm sends the low setpoint, the quirk confirms it. Whether the preset is imposed while VTherm is off is an open question (below). Default until answered: impose nothing, as `tuya_tv02`.
6. **Detection by model.** `BRT-100-TRV` in the model or model id, or `TS0601` with `_TZE200_b6wax7g0`. Same style as `tuya_tv02.match_device`.
7. **Zigbee2MQTT only.** ZHA preset names differ (see `tuya_tv02`). Not supported until a ZHA user reports data.
8. **Scope `over_climate`, type `climate`,** as the other Tuya quirks.

## Risks / Trade-offs

- **One tester.** Two valves, one confirmed fingerprint. Detection by model may match the two other manufacturers that Zigbee2MQTT lists for the model, with unknown behavior.
- **`temporary_manual` loops.** If the valve goes to `temporary_manual` after a wheel turn, correcting it to `manual` can fight the user and loop. The 3-correction limit bounds it. See the open question on the preset after a wheel turn.
- **Mechanical closing is not proved.** Only the setpoint reported by Home Assistant is checked. A confirmed low setpoint does not prove that water stopped.
- **Resend and wheel.** A resend can overwrite a turn made just after VTherm wrote. The tolerance and the delay must keep this window short.
- **Registry data unknown.** How the model and manufacturer show in the Home Assistant device registry is not checked on a real device.

## Migration Plan

New quirk, off by default. No migration. Rollback: remove the quirk from the VTherm.

## Open Questions

For the author of issue #14:

1. Which preset does the valve report after a turn of the wheel: `manual` or `temporary_manual`?
2. Can you send the Home Assistant device registry entry of the second valve (model, model id, manufacturer)?
3. Can you send the raw attributes of the climate entity of one valve (`preset_modes`, `preset_mode`, `min_temp`, `max_temp`, `temperature`)?
4. Zigbee2MQTT only, or also ZHA?
5. What do you want when VTherm is off: nothing, or the preset `manual` with a low setpoint?