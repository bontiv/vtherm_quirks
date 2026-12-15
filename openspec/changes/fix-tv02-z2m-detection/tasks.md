# Tasks

## 1. Detection of the integration

- [x] 1.1 In `custom_components/vtherm_quirks/quirks/tuya_tv02.py`, make `_is_zha()` return False when `Z2M_MANUAL` or `Z2M_SCHEDULE`
  is in `preset_modes`, and otherwise keep the test on `ZHA_MANUAL` / `ZHA_SCHEDULE`; add a short comment that the MQTT climate of Home
  Assistant puts `none` first in the presets. Verify with the tests of group 2.
- [x] 1.2 Update the module docstring of `tuya_tv02.py` if it states how Zigbee2MQTT and ZHA are told apart. Verify by reading it.

## 2. Tests

- [x] 2.1 In `tests/quirks/test_tuya_tv02.py`, set `Z2M_PRESETS` to the list Home Assistant shows under Zigbee2MQTT:
  `["none", "auto", "manual", "holiday"]`, so every existing Zigbee2MQTT test runs with `none` in the list; keep `ZHA_PRESETS` as it
  is. Verify that the existing Zigbee2MQTT tests (`test_hook_heat_sends_manual`, `test_correction`, `test_keep_schedule`,
  `test_corrections_stop_and_report`, ...) fail before task 1.1 and pass after it.
- [x] 2.2 Add a test for the scenario of the issue: presets `["none", "auto", "manual", "holiday"]`, preset `manual`, VTherm in heat:
  no preset sent and no `preset_keeps_changing` issue. Keep `test_hook_heat_sends_none_under_zha` and add a ZHA state tracking case
  (preset `schedule` corrected to `none`). Verify with `pytest tests/quirks/test_tuya_tv02.py`.
- [x] 2.3 Run the whole test suite and verify it passes (`pytest`).

## 3. Changelog

- [x] 3.1 Add to `CHANGELOG.md`, under `## [Unreleased]`, a `### Fixed` entry: "Tuya TV02: under Zigbee2MQTT the quirk took the valve
  for a ZHA one, because Home Assistant adds the preset `none`, and kept setting `none` instead of `manual` until the repair
  `preset_keeps_changing` (#15)." Verify the section format matches the existing ones.
