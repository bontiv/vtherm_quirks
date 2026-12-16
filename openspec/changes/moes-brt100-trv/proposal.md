# Proposal

## Why

The MOES BRT-100-TRV (Tuya TS0601, manufacturer `_TZE200_b6wax7g0`) exposes only `heat` as HVAC mode. Its preset `manual` is required for the valve to follow the setpoint, and nothing puts it back when the valve leaves it (wheel, schedule, reset). VTherm off sends an `off` the valve does not have, so the valve keeps heating. The setpoint written by VTherm can also be lost on the radio without any error. The author of issue #14 works around all three with scripts and automations in Home Assistant, and asks for a quirk. See issue #14.

## What Changes

- Add a quirk `moes_brt100` for the BRT-100-TRV under Zigbee2MQTT, based on the shared Tuya preset base class.
- The quirk keeps the preset `manual` in every mode of VTherm (the valve has only the mode `heat`), and puts it back when it changes.
- When VTherm turns off or goes to sleep, the quirk sends a low setpoint, the option `off_setpoint` (5 °C by default), since the valve has no `off`.
- The quirk confirms each setpoint written to the valve (by VTherm, or the off setpoint), and sends it again when the valve does not report it.
- Detection by model or model id `BRT-100-TRV` (confirmed on the author's 2 valves), Zigbee2MQTT only. Never by the description or the manufacturer, which other Moes valves share.
- The quirk acts through the setpoint and the preset only. It never writes the valve position or the valve state, which are read only in Zigbee2MQTT.
- Add translations (en, fr, de), tests and a page `docs/quirks/moes_brt100.md`.

## Non-goals

- No direct regulation of the valve: `position` and `valve_state` stay read only.
- No 5 to 22 °C range: this is a user preference of the author, not a property of the valve.
- No 35 °C off-season setpoint: not validated by the author, above the 22 °C limit he uses, and out of scope.
- No data freshness check (`last_seen`), no window contacts, no start-up acknowledgement, no global heating mode, no send queue. These belong to the supervision of the author's installation.
- No claim that the valve closes mechanically: only the setpoint reported by Home Assistant can be checked.
- No ZHA support.
- No rewrite of the setpoint after a correction of the preset, even when the internal schedule of the valve changed it (unlike `restore_setpoint` of `tuya_tv02`). The schedule of the valve is a preference of the user.

## Capabilities

### New Capabilities
- `moes-brt100-trv`: the quirk for the MOES BRT-100-TRV, its detection, the preset it keeps, the off setpoint and the setpoint confirmation.

### Modified Capabilities

## Impact

- New module `custom_components/vtherm_quirks/quirks/moes_brt100.py`, reusing `quirks/_tuya_preset.py` (see `moes_trv601.py` and `tuya_tv02.py`).
- The quirk listens to the state of its VTherm entity and reads its internal attribute `vtherm_over_climate` (last setpoint sent), as `tuya_tv02` does.
- Translations (option and repair issue), README quirk list, new docs page, tests.
- No new dependency, no change to the manager or to the base classes.
