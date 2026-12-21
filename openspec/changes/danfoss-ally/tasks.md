# Tasks

## 1. Quirk

- [x] 1.1 Create `quirks/danfoss_ally.py` with `quirk_id = "danfoss_ally"`, scope `over_climate`, one entity role for the external sensor number. Verify with `tests/test_registry.py` (discovered and compatible with `over_climate` only).
- [x] 1.2 Implement `match_device` for Zigbee2MQTT only, on the model or the model id `014G2461`, `014G2463` or `701721` (the Zigbee ids `eTRV0100` and the like never reach Home Assistant), in the same way as the other quirks (upper case, exact or ending with `(<model>)`). Verify in `tests/quirks/test_danfoss_ally.py` with fake registry entries: one device per model and per model id, and the device as Zigbee2MQTT registers it (model `Ally thermostat`, model id `014G2461`, manufacturer `Danfoss`) (offered), a device named only `Ally`, a Zigbee model id such as `eTRV0100`, another Danfoss model and a ZHA device (not offered).
- [x] 1.3 Write `current_temperature` of the thermostat runtime scaled by 100 and rounded, at most `3500`. Verify: 21.0 gives 2100, 21.34 gives 2134, 36.0 gives 3500 and `1e308` gives 3500 without an error in the tests.
- [x] 1.4 Refresh the value every 25 minutes, on a change of at least 0.1 °C no more often than every 5 minutes, and when the valve reports `-8000`. Verify with timed tests, including the reset to `-8000`, which makes the quirk write the current temperature.
- [x] 1.5 Write nothing when `current_temperature` is `None` or not a number (no `0`, no `-8000`). Verify with tests on the refresh, on a change and on the reset to `-8000` with an unknown temperature: no service call.
- [x] 1.6 Never write `-8000`: skip the write when the scaled value is below `-7999`, write `-7999` at the lower bound. Verify with tests on -85.0 °C (no write), -79.99 °C (`-7999`), and a check over a range of temperatures that no written value is `-8000` or outside `-7999`..`3500`.
- [x] 1.7 Raise the repair `sync_device_internal_temp` when the synchronization is on, without pausing the writes of the quirk (the user must disable the synchronization). Verify in the same file.
- [x] 1.8 Check that no service call touches the position, the setpoint or the HVAC mode. Verify in the same file.

- [x] 1.9 Write once at startup when the room temperature is known, and nothing at startup when it is unknown or unavailable (no `0`, no `-8000`). Verify in `tests/quirks/test_danfoss_ally.py`: a known temperature gives one write at start and none before the refresh, an unknown one gives no write at start, then a write when the temperature becomes known.
- [x] 1.10 Skip the write while the external sensor entity is missing or `unavailable` (Home Assistant drops the call silently), keep the value to write unchanged, and write it at the next trigger or when the entity is available again. An `unknown` state is written. Verify in `tests/quirks/test_danfoss_ally.py`: unavailable at startup, at a change and at a refresh gives no service call, and the value is written once the entity is back or at the next trigger; no state gives no call; a valve back with nothing to write gives no call; `unknown` is written.
- [x] 1.11 Document the 5 minutes as the Room Sensor Mode figure (`radiator_covered` is not read), and the retry of a failed write. Verify with `test_changes_are_written_every_5_minutes_at_most`, `test_a_failed_write_is_retried_after_the_delay` and `test_a_failed_write_forgets_the_last_value`.

- [x] 1.12 Log a warning once per unavailable period of the external sensor entity (not at every trigger), armed again when it is available, without a repair. Verify with `test_an_unavailable_valve_is_warned_once_per_unavailable_period`.
- [x] 1.13 Run one write at a time, in the order they started. Verify with `test_writes_do_not_overlap`.

## 2. Texts

- [x] 2.1 Add the translations in `translations/en.json`, `fr.json` and `de.json`. Verify with the existing config flow tests.
- [x] 2.2 Add `docs/quirks/danfoss_ally.md` and list the quirk in the README files. Verify by reading the page against the spec scenarios.

## 3. Validation

- [x] 3.1 Run `pytest` and make sure the whole suite passes.
- [ ] 3.2 Ask the reporter of #25 to test the beta on his Ally valves and to confirm the entity names and the `model` and `model_id` that Home Assistant shows. Verify with a comment on issue #25.
