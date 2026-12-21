# Moes BRT-100-TRV

The `moes_brt100` quirk keeps the Moes BRT-100-TRV radiator valve under the control of Versatile Thermostat (VTherm) under Zigbee2MQTT. It acts through the setpoint and the preset only. It never writes the position or the state of the valve, which are read only in Zigbee2MQTT.

## Covered model

The BRT-100-TRV is a Tuya TS0601 valve (Zigbee manufacturer name `_TZE200_b6wax7g0` on the valves of the author of issue #14). Zigbee2MQTT lists 3 manufacturers for this model; only the one above was checked.

The quirk is offered for a Zigbee2MQTT device whose model or model id is `BRT-100-TRV`, or ends with `(BRT-100-TRV)` (older Zigbee2MQTT versions). It never matches the description `Thermostatic radiator valve` or the manufacturer `Moes`: the Moes TV01-ZB and TRV801 share both and have their own quirks. The Zigbee fingerprint is not used, because Home Assistant does not show it for a Zigbee2MQTT device.

ZHA is not covered.

## Why a quirk

- The climate entity has the hvac mode `heat` only. The preset `manual` is needed for the valve to follow the setpoint, and nothing puts it back when the valve leaves it.
- The `off` that VTherm sends is not a mode of the valve, so the valve keeps heating at its last setpoint.
- A setpoint written by VTherm can be lost on the radio without any error.

## Behavior

- **Preset.** The preset is kept at `manual` in every mode of VTherm, off included. It is set before VTherm sends its hvac mode, and set again when the valve leaves it. The hvac mode of the valve is never changed. After 3 corrections in a row the quirk stops and raises a repair issue, until VTherm changes mode.
- **Off setpoint.** When VTherm turns off or goes to sleep, the quirk sends the off setpoint (option `off_setpoint`, 5 °C by default, bounded to the `min_temp` and `max_temp` of the climate entity) before VTherm sends its command. It does so once per switch off, never after a turn of the wheel. VTherm sends `off` again when Home Assistant starts or the thermostat reloads while it is off: the quirk then sends the off setpoint too. If the valve is unavailable at that time, the quirk sends it once when the valve is back and VTherm is still off. When VTherm heats again, it sends its own setpoint; the quirk only checks it.
- **Confirmation.** After each setpoint written, by VTherm or as the off setpoint, the quirk waits 30 seconds, then compares the setpoint reported by the valve with the one written. When it differs, it sends it again, 3 times at most, then raises the repair issue `setpoint_not_confirmed`. The issue is removed when the valve reports the setpoint or when a new setpoint is written.
- **Rounding.** A reported setpoint matches when it differs from the expected one by at most half of the `target_temp_step` of the climate entity (0.25 °C when it has none). With a step of 1 °C, 19 or 20 matches 19.5, and a lost write from 19 to 20 does not. A lost write of 19.5 while the valve stays at 19 is taken as confirmed.
- **Wheel.** A setpoint that changes with no write pending is a turn of the wheel, also while VTherm is off. The quirk does not correct it: following it is the job of VTherm (Follow Device Changes). The preset stays `manual` after a turn of the wheel, so a turn never triggers a preset correction.
- Nothing is sent while the valve is unavailable.

## Option

| Option | Default | Meaning |
|---|---|---|
| Setpoint when the thermostat is off (`off_setpoint`) | 5 °C | Low setpoint sent when VTherm turns off or goes to sleep. |

Keep it at or above the minimum set on the valve (the limits of the valve are a user setting in Zigbee2MQTT, 5 to 22 °C on the valves of the author): under it, the valve may bound it and never report it, and the quirk ends in the repair issue.

The quirk has no entity to set.

## Repair issues

| Issue | Severity | Meaning |
|---|---|---|
| `preset_keeps_changing` | warning | The valve left `manual` again after 3 corrections. Look for what changes the preset: the valve itself, an automation or another integration. |
| `setpoint_not_confirmed` | warning | The valve did not report the setpoint after the first write and 3 resends (4 writes). Check the battery, the radio range, the limits set on the valve and what else writes its setpoint. |

## Settings of the VTherm

- Thermostat type: `over_climate`, with or without direct valve control. The valve has no adjustable opening.
- No other setting is needed.

## Limits and risks

- **Not covered on purpose:** the direct regulation of the valve (`position` and `valve_state` stay read only), a 5 to 22 °C range (a user setting, not a property of the valve), the 35 °C off-season setpoint, the freshness of the data (`last_seen`), window contacts and a global heating mode.
- **The `off` of VTherm is refused.** The valve does not list `off`, so Home Assistant or Zigbee2MQTT may log an error when VTherm turns off. The quirk cannot cancel that command.
- **Setpoint after a preset correction.** When the valve leaves `manual` and its internal schedule changes the setpoint, the quirk sets `manual` again and does not write the setpoint back (unlike `restore_setpoint` of `tuya_tv02`). This is on purpose: the schedule of the valve is a user preference.
- **Mechanical closing is not proved.** Only the setpoint reported by Home Assistant is checked. A confirmed low setpoint does not prove that water stopped.
- **Follow Device Changes.** A resend of the off setpoint comes after the 15 seconds during which VTherm ignores the setpoint changes of the valve. With Follow Device Changes on, VTherm may take it as a user change.
- **Wheel turns of one step.** VTherm ignores a setpoint reported by the valve within one `target_temp_step` of the last one it sent. With a step of 1 °C, a turn of 1 °C is not followed by VTherm, and the quirk does not correct it either.
- **Resend and wheel.** A resend can overwrite a turn of the wheel made while a write is pending.
- **Your own automations.** If you already send a fallback setpoint when VTherm is off, set `off_setpoint` to the same value or remove the automation. Both may send a setpoint; the limit of 3 resends bounds it.
- **Setpoint sent by VTherm.** It is read in `underlying_diagnostics` of the thermostat (`last_sent_temperature`, `vtherm_api` 0.14.1 or later, Versatile Thermostat 12.1.1 or later). Without it, the quirk reads the attribute `underlying_temperature_tracking` of the VTherm entity, which a core older than Versatile Thermostat 12.1.1 still publishes. If neither has the setpoint, the setpoints of VTherm are not confirmed (the off setpoint still is) and a warning is logged once. The target temperature of VTherm is never used instead, so a wheel turn is never corrected.
- The identifiers of the device in the Home Assistant registry are not confirmed on a real device yet. If the quirk is not proposed for your valve, choose it by hand and report the manufacturer, model and model id of your device on issue #14.
