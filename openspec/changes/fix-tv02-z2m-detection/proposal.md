# Proposal

## Why

Under Zigbee2MQTT, the Tuya TV02 quirk believes the valve is handled by ZHA and enforces the preset `none` instead of `manual`
(issue #15). The valve never reaches the wanted preset, the quirk corrects it `MAX_CORRECTIONS` times, then raises the repair
`preset_keeps_changing` and stops guarding the valve. The quirk is useless for every Zigbee2MQTT user of the TV02 and its white labels.

The cause: the MQTT climate of Home Assistant always puts `none` first in `preset_modes` when the device has presets (checked in Home
Assistant 2026.11.0, `homeassistant/components/mqtt/climate.py`: `presets.insert(0, PRESET_NONE)`). A Zigbee2MQTT TV02 therefore
shows `['none', 'auto', 'manual', 'holiday']`, and the quirk takes the presence of `none` as the sign of ZHA.

## What Changes

- The TV02 quirk recognises Zigbee2MQTT first: when the preset list holds `manual` or `auto`, the valve is under Zigbee2MQTT, even if
  `none` is also in the list. Only otherwise does `none` or `schedule` mean ZHA.
- Under Zigbee2MQTT the quirk enforces `manual` (and accepts `auto` with the option `keep_schedule`), as it was always meant to; under
  ZHA it keeps enforcing `none` (and accepts `schedule`).
- The tests describe a Zigbee2MQTT valve as Home Assistant really shows it, with `none` in its presets.
- The changelog gets a `Fixed` entry in `## [Unreleased]`.

Other Tuya quirks were checked: the base class `TuyaPresetQuirk` does not detect the integration, and `moes_trv601` only knows the
Zigbee2MQTT presets (`manual`, `auto`, `off`, `on`) with no ZHA branch, so the extra `none` changes nothing for it. They are not changed.

## Capabilities

### New Capabilities
- `tuya-tv02-preset`: which preset the Tuya TV02 quirk enforces on the valve, depending on the integration (Zigbee2MQTT or ZHA) that
  exposes it.

### Modified Capabilities

## Impact

- Code: `custom_components/vtherm_quirks/quirks/tuya_tv02.py` (detection of the integration only).
- Tests: `tests/quirks/test_tuya_tv02.py`.
- Docs: `CHANGELOG.md`.
- No change of options, translations, entity roles or repairs. Users under Zigbee2MQTT who already have the repair
  `preset_keeps_changing` see it go away after the update restarts the integration, or when VTherm changes mode (existing behaviour of the base class).
