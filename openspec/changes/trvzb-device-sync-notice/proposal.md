# Proposal

## Why

The page `docs/quirks/sonoff_trvzb.md` says the device temperature synchronization of VTherm is "compatible" and tells users to switch `temperature_sensor_select` to `remote_temperature` themselves. This hides a fact: the quirk writes the closing degree as `100 - opening` after every valve command, so the idle and heating positions are the same. The sensor select cannot change the valve position. With direct valve control the synchronization only adds Zigbee traffic. See issue #21, where a user believed the select made the TRV idle and close early.

## What Changes

- Docs: state that the synchronization is not needed, that closing degree = 100 - opening so the select does not matter, and add a troubleshooting entry.
- Repair: `check_configuration` of `sonoff_trvzb` reports a WARNING `sync_device_internal_temp_unneeded` when the VTherm has `sync_device_internal_temp` on. It has its own translation key (en, fr, de): the existing key `sync_device_internal_temp` says the quirk "needs" the synchronization off, which is false for the TRVZB.
- The quirk never writes `temperature_sensor_select`.
- `CHANGELOG.md` entry.

Out of scope: a quirk or a mode for the TRVZB without valve control (synchronization is needed there); any change of the closing degree logic.

## Capabilities

### New Capabilities
- `sonoff-trvzb-configuration`: what the TRVZB quirk reports and documents about the VTherm settings.

### Modified Capabilities

## Impact

- `custom_components/vtherm_quirks/quirks/sonoff_trvzb.py`, `translations/{en,fr,de}.json`.
- `tests/quirks/test_sonoff_trvzb.py`, `docs/quirks/sonoff_trvzb.md`, `CHANGELOG.md`.
- No new dependency, no change of options.
