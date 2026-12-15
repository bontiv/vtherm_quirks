# Tasks

## 1. Quirk

- [x] 1.1 In `quirks/eurotronic_spzb0001.py`, add the constant `COZB0001_MODEL = "COZB0001"` and make `match_device` accept either model in `model` or `model_id`. Update the title and the module docstring to name both models. Keep `quirk_id`. Verify with the tests of task 2.
- [x] 1.2 Update the `title` class attribute and the `eurotronic_spzb0001` key (line 157) in `translations/en.json`, `fr.json` and `de.json` to "Eurotronic Spirit Zigbee SPZB0001 / Comet Zigbee COZB0001 (Zigbee2MQTT)". Verify with the existing translation and config flow tests.

## 2. Tests

- [x] 2.1 In `tests/quirks/test_eurotronic_spzb0001.py`, extend `test_match_device`: Comet with model "Comet Zigbee wireless heater thermostat (COZB0001)" and no model id; Comet with `model_id` "COZB0001"; the Spirit cases stay unchanged. Verify they pass with `detect_quirk`.
- [x] 2.2 Extend `test_match_device_rejects`: COZB0001 under ZHA, and COZB0001 from another manufacturer. Verify they fail to match.
- [x] 2.3 Add one test that a Comet gets the same behavior: `trv_mode` 2 with the direct valve control leads to the write of 1. Reuse the existing enforcement fixtures.

## 3. Documentation

- [x] 3.1 Update `docs/quirks/eurotronic_spzb0001.md`: title and intro for both models; Supported setups lists SPZB0001 and COZB0001; a section "Reporting in Zigbee2MQTT" (configure the reporting of `trv_mode` and `valve_position`; without it a reset after a battery pull is seen only at Home Assistant startup or when the thermostat leaves OFF); replace "COZB0001 ... is not detected" in "Limits" by what is and is not checked; state that `over_valve` is not covered. Verify by reading the page against the spec scenarios.
- [x] 3.2 Update the line of `eurotronic_spzb0001` in `README.md`, `README.fr.md` and `README.de.md` to name both models. Verify with `git grep -n SPZB0001 README*`.
- [x] 3.3 Add under `## [Unreleased]` in `CHANGELOG.md` a `### Added` entry: the quirk `eurotronic_spzb0001` also detects the Eurotronic Comet Zigbee COZB0001, with the Zigbee2MQTT reporting prerequisite. Verify it follows the format of the previous sections.

## 4. Validation

- [x] 4.1 Run `pytest` and make sure the whole suite passes, and `openspec validate eurotronic-comet-cozb0001`.
- [ ] 4.2 Ask the issue author for the registry `model` and `model_id` of a Comet, whether the thermostat uses direct valve control, and a test result. Verify with a comment on issue #12.
