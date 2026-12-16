# Proposal

## Why

The MOES BRT-100-TRV (Tuya TS0601, manufacturer `_TZE200_b6wax7g0`) exposes only `heat` as HVAC mode. Its preset `manual` is required for the valve to follow the setpoint, and nothing puts it back when the valve leaves it (wheel, schedule, reset). The setpoint written by VTherm can also be lost on the radio without any error. The author of issue #14 works around both with scripts and automations in Home Assistant, and asks for a quirk. See issue #14.

## What Changes

- Add a quirk `moes_brt100` for the BRT-100-TRV under Zigbee2MQTT, based on the shared Tuya preset base class.
- The quirk keeps the preset `manual` while VTherm heats and while VTherm is off (the valve has only the mode `heat`), and puts it back when it changes.
- The quirk confirms the setpoint after a write, including the low fallback setpoint sent when VTherm is off, and sends it again when the valve does not report it.
- Detection by model id `BRT-100-TRV`, or by `TS0601` with `_TZE200_b6wax7g0` (both confirmed on the author's 2 valves, Zigbee2MQTT only).
- The quirk acts through the setpoint and the preset only. It never writes the valve position or the valve state, which are read only in Zigbee2MQTT.
- Add translations (en, fr, de), tests and a page `docs/quirks/moes_brt100.md`.

## Non-goals

- No direct regulation of the valve: `position` and `valve_state` stay read only.
- No 5 to 22 °C range: this is a user preference of the author, not a property of the valve.
- No 35 °C off-season setpoint (the equivalent of the sleep mode of VTherm): not validated by the author, above the 22 °C limit he uses, and out of scope.
- No data freshness check (`last_seen`), no window contacts, no start-up acknowledgement, no global heating mode, no send queue. These belong to the supervision of the author's installation.
- No claim that the valve closes mechanically: only the setpoint reported by Home Assistant can be checked.

## Capabilities

### New Capabilities
- `moes-brt100-trv`: the quirk for the MOES BRT-100-TRV, its detection, the preset it keeps and the setpoint confirmation.

### Modified Capabilities

## Impact

- New module `custom_components/vtherm_quirks/quirks/moes_brt100.py`, reusing `quirks/_tuya_preset.py` (see `moes_trv601.py` and `tuya_tv02.py`).
- Translations, README quirk list, new docs page, tests.
- No new dependency, no change to the manager or to the base classes.