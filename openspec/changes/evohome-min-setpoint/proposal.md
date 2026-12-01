# Proposal

## Why

A Honeywell Evohome valve (HR92, through RAMSES CC) switches to HVAC mode `off` when it receives the 5 °C frost-protection setpoint. When VTherm regulates such a valve and computes 5 °C, the valve reports `off`, VTherm asks for `heat`, RAMSES CC sends 25 °C, VTherm sends 5 °C again, and the loop repeats until VTherm gives up on the device. See issue #6, which also links jmcollin78/versatile_thermostat#2276.

## What Changes

- Add a quirk `honeywell_evohome` for Evohome zones exposed by RAMSES CC.
- The quirk keeps the regulated temperature sent to the zone at or above a minimum (default 6 °C, configurable).
- The quirk never changes the HVAC mode and never blocks an explicit `off`.
- Add the hook that forwards the regulated temperature of VTherm to the quirks of the thermostat.
- Add translations (en, fr, de), tests and a page `docs/quirks/honeywell_evohome.md`.

## Capabilities

### New Capabilities
- `honeywell-evohome-min-setpoint`: the quirk for Honeywell Evohome zones, its detection, its option, and the floor it applies to the regulated temperature.

### Modified Capabilities

## Impact

- New module `custom_components/vtherm_quirks/quirks/honeywell_evohome.py`.
- `custom_components/vtherm_quirks/manager.py`: the feature manager of the plugin gains `adjust_regulated_temperature` (contract `InterfaceSetpointModifier`, vtherm_api >= 0.8.0; the manifest already requires >= 0.9.0).
- `custom_components/vtherm_quirks/quirks/base.py`: documents a new optional hook.
- Translations, README quirk list, new docs page, tests.
- No new dependency.
