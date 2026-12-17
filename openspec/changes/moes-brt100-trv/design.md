# Design

## Context

Issue #14 asks for the MOES BRT-100-TRV, a Tuya TS0601 valve (manufacturer `_TZE200_b6wax7g0`). The author supplied an extract of his Home Assistant setup (scripts, templates, test notes). It is untrusted data: it was used to find the behaviors to cover, not copied.

Facts, from [Zigbee2MQTT](https://www.zigbee2mqtt.io/devices/BRT-100-TRV.html) and from the author (answers of 16 December 2026, on his 2 valves):

- Identity of both valves: manufacturer `Moes`, model `Thermostatic radiator valve`, model id `BRT-100-TRV`, Zigbee model `TS0601`, Zigbee manufacturer `_TZE200_b6wax7g0`, hardware 1, Zigbee module 1.0.3, MCU module 2.0.1. The fingerprint is confirmed on both. Zigbee2MQTT lists 3 manufacturers for this model.
- Zigbee2MQTT 2.14.4-1 only, no ZHA.
- The climate entity exposes `heat` only (`hvac_modes: [heat]`). `off` does not exist.
- Attributes of the climate entity: `min_temp` 0, `max_temp` 35, `target_temp_step` 1, `preset_modes` `none`, `programming`, `manual`, `temporary_manual`, `holiday`, `supported_features` 401, current preset `manual`.
- Two different minimums exist. The `min_temp` of the climate entity is 0. The limits set on the valves (a setting of the valve in Zigbee2MQTT) are 5 to 22 °C: a user setting, not a property of the model. "Minimum of the valve" below means this setting.
- `manual` is a preset, needed for the valve to follow the setpoint. Nothing puts it back today.
- After a turn of the wheel the preset stays `manual` and never becomes `temporary_manual` (test: setpoint 19 to 20 °C, back to 19 °C 21 s later).
- `position` and `valve_state` are read only. The wheel changes the setpoint.
- A setpoint under the minimum of the valve closes it.
- When VTherm is off, the author's own automations send a fallback setpoint of 5 °C and keep the mode `heat` and the preset `manual`.

Facts from the code of VTherm (`versatile_thermostat`, 18 November 2026):

- VTherm off sends the HVAC mode `off` to the valve as it is (`get_underlying_hvac_mode`, `UnderlyingClimate.set_hvac_mode`). VTherm sleep is sent as `off` too. No setpoint is sent instead, so without the author's automations the valve keeps heating at its last setpoint. The valve does not list `off`, so the command is expected to be refused.
- While VTherm is off it sends no setpoint (`_send_regulated_temperature`).
- When VTherm sends `heat` again, it sends `last_sent_temperature` again 2 s later (`callback_resend_temp`).
- VTherm bounds every setpoint it sends to the `min_temp` and `max_temp` of the climate entity (`clamp_sent_value`).
- With Follow Device Changes, VTherm ignores a setpoint reported by the valve within one `target_temp_step` of `last_sent_temperature` ("ambiguous"), and ignores any setpoint change for 15 s after it sent `off` (`sent_off_recently`).
- The quirks receive no hook when VTherm writes a setpoint. The last setpoint sent is visible in the `vtherm_over_climate` attribute of the VTherm entity (`underlying_temperature_tracking.underlyings.<entity>.last_sent_temperature`), an internal attribute, not a contract.

Existing code: `quirks/_tuya_preset.py` (preset kept in line with the VTherm mode, 3 corrections, repair issue), used by `moes_trv601.py` and `tuya_tv02.py`. `tuya_tv02.py` also reads the last setpoint VTherm sent and writes it again. The manager attaches one quirk per underlying entity, and `detect_quirk` takes the first quirk that matches a device.

## Goals / Non-Goals

**Goals:** keep `manual`; send a low setpoint when VTherm is off; confirm each setpoint and send it again when missing.

**Non-Goals:** direct valve regulation; the 5 to 22 °C range (user preference); the 35 °C off-season setpoint; data freshness, window contacts, start-up acknowledgement, global mode and send queue (supervision of the author's installation); ZHA; restoring the setpoint after a correction of the preset (unlike `restore_setpoint` of `tuya_tv02`), because the internal schedule of the valve is a preference of the user.

## Decisions

1. **Subclass `TuyaPresetQuirk`.** The target preset is `manual` in every mode of VTherm, off included. This reuses the hook, the state tracking, the 3 corrections and the repair issue. Alternative: a new base class. Rejected, nothing here needs it. Alternative: extend `moes_trv601`, the other Moes quirk. Rejected: the BRT-100-TRV has its own Zigbee2MQTT definition, with other presets, no preset `off` and no `auto`, so each method, the options (`keep_schedule` there, `off_setpoint` here) and the checks would branch on the model, and a change for one valve could break the other. The only shared behavior, keeping `manual`, is already in `_tuya_preset.py`. One quirk covers one Zigbee2MQTT definition and its white labels, as `tuya_tv02` and `moes_trv601` do. If the setpoint confirmation proves useful for other Tuya valves, it moves to a shared base in a later change, without merging the quirks.
2. **No `keep_schedule` option.** The author needs `manual`. An option can be added later if a user asks.
3. **Setpoint confirmation in the quirk.** The quirk listens to the state of its VTherm entity itself (no change to the manager or to the base classes). A write is pending from the moment one of these happens:
   - `last_sent_temperature` of its valve changes: the expected value is that value;
   - the hook announces a new mode of VTherm: the expected value is the off setpoint for `off` and `sleep` (see 5), `last_sent_temperature` otherwise;
   - the quirk writes the off setpoint.

   `SETPOINT_CONFIRM_DELAY` (30 s, the delay of the author's script) after the write, the quirk compares the climate attribute `temperature` with the expected value (see 9). When it matches, the write is confirmed. When it does not, the quirk sends the expected value again with `climate.set_temperature` and waits the same delay, at most `MAX_SETPOINT_RESENDS` (3) times after the first write. Then it stops and adds the repair issue `setpoint_not_confirmed`. The issue is cleared when a new write is pending or when the valve reports the expected value. The delay and the count are constants, not options. Alternative: a blocking wait in the hook, as the author's script does. Rejected, it would hold the VTherm command.
4. **Wheel changes are not corrected.** A setpoint that differs from the expected one with no write pending is a user action, also while VTherm is off. Following it is the job of VTherm (Follow Device Changes in the author's setup). The quirk only confirms writes. The preset stays `manual` after a wheel turn, so a wheel turn never triggers a preset correction.
5. **Off is a low setpoint written by the quirk.** When the hook announces `off` or `sleep`, the quirk sends the off setpoint with `climate.set_temperature` before VTherm sends its command, keeps the mode `heat` and the preset `manual`, and confirms the value as in 3. Writing in the hook puts the write inside the 15 s during which VTherm ignores the setpoint changes of the valve. The quirk writes the off setpoint only when VTherm enters off or sleep, never after a wheel turn. VTherm also sends `off` when HA starts or the thermostat reloads while it is off (`check_initial_state`): the first hook has no previous mode and the quirk writes the off setpoint then too, which is the safe choice (otherwise the valve heats). When the valve is unavailable at that time, the quirk keeps "off to write" and sends it once when the valve is back and VTherm is still off; heating again clears it. When VTherm heats again, it sends `last_sent_temperature` itself (2 s later): the quirk does not write it, it confirms it. Alternative: leave the off setpoint to the user's automations. Rejected: without them VTherm off leaves the valve heating.
6. **Detection by model and model id only.** The quirk matches a Zigbee2MQTT device (`is_z2m`) whose model or model id is `BRT-100-TRV`, exactly or as the end `(BRT-100-TRV)` of an older Zigbee2MQTT description, as in `tuya_tv02`. It never matches on the description `Thermostatic radiator valve` or on the manufacturer `Moes`: the TV01-ZB (`tuya_tv02`) and the TRV801 (`moes_trv601`) share both. The fingerprint `TS0601` with `_TZE200_b6wax7g0` is not used: it is the form of the ZHA registry, which is not supported. A check on the 3 quirks with sample devices found no device matched by more than one quirk.
7. **Zigbee2MQTT only.** Confirmed by the author (no ZHA). ZHA preset names differ (see `tuya_tv02`). Not supported until a ZHA user reports data.
8. **Scope `over_climate`, type `climate`,** as the other Tuya quirks. Title `Moes BRT-100-TRV (Zigbee2MQTT)`, so it is not confused with the other Moes quirks in the config flow.
9. **Compare setpoints at half the step of the valve.** The valve has `target_temp_step` 1. A setpoint such as 19.5 °C may be reported rounded. A reported value matches when it differs from the expected one by at most half of `target_temp_step` (inclusive), or 0.25 when the attribute is missing. So 19 or 20 for 19.5 matches, and a lost write from 19 to 20 does not. A lost write of 19.5 while the valve stays at 19 is taken as confirmed: accepted.
10. **Option `off_setpoint`.** The off setpoint is an option of the quirk, 5 °C by default (the value of the author), bounded to the `min_temp` and `max_temp` of the climate entity when sent. It is a user choice, unlike the delay and the count of 3. It should not be under the minimum of the valve (see Open Questions).

## Risks / Trade-offs

- **Two valves of one author.** The model id may cover the two other manufacturers of the model, with unknown behavior. Both known valves share one fingerprint.
- **Mechanical closing is not proved.** Only the setpoint reported by Home Assistant is checked. A confirmed low setpoint does not prove that water stopped. The author confirms that his 5 °C fallback does not guarantee mechanical closing.
- **The `off` command of VTherm is refused.** The valve does not list `off`. The quirk cannot cancel that command; the errors it may log are documented.
- **Internal attribute.** `last_sent_temperature` is read from an attribute of VTherm that is not a contract. If it disappears, the quirk confirms nothing; the tests pin its form. The target temperature of VTherm is never used instead: a setpoint VTherm did not send could overwrite a wheel turn.
- **Off setpoint and Follow Device Changes.** A resend of the off setpoint comes after the 15 s during which VTherm ignores the valve. With Follow Device Changes on, VTherm may take it as a user change.
- **Wheel turns of one step.** VTherm ignores a valve setpoint within one step of the last one it sent. With a step of 1 °C, a wheel turn of 1 °C is not followed by VTherm, and the quirk does not correct it either.
- **Resend and wheel.** A resend can overwrite a turn made while a write is pending. The pending window ends as soon as the valve reports the value.
- **Author protections.** The author keeps his own protections during the tests. The quirk and his automations may both send a setpoint. The limit of 3 resends bounds it.

## Migration Plan

New quirk, off by default. No migration. Rollback: remove the quirk from the VTherm. A user with automations that already send a fallback setpoint should set `off_setpoint` to the same value or remove them.

## Open Questions

1. Does the Home Assistant device registry show the values the author gave (manufacturer `Moes`, model `Thermostatic radiator valve`, model id `BRT-100-TRV`)? To check on the beta.
2. How do the 2 other manufacturers that Zigbee2MQTT lists behave? No data. Not blocking.
3. Does the valve report a rounded setpoint when VTherm sends a value that is not a whole degree? To check during the tests (decision 9).
4. Does the valve bound a setpoint to its own limits (5 to 22 °C)? If it does, an `off_setpoint` under the minimum of the valve is never confirmed and ends in the repair issue.
5. With Follow Device Changes on, does VTherm take a resent off setpoint as a user change? To check on the beta (author's setup).
