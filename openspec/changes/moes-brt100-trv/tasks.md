# Tasks

## 1. Quirk

- [ ] 1.1 Create `quirks/moes_brt100.py` with `quirk_id = "moes_brt100"`, type `climate`, scope `over_climate`, no entity role, based on `TuyaPresetQuirk`. Verify with `tests/test_registry.py` (discovered, compatible with over_climate only).
- [ ] 1.2 Implement `match_device`: model or model id `BRT-100-TRV`, or `TS0601` with manufacturer `_TZE200_b6wax7g0`. Verify in `tests/quirks/test_moes_brt100.py` with fake registry entries: both matches, another manufacturer, another integration.
- [ ] 1.3 Implement the target preset `manual` while VTherm heats and nothing while VTherm is off. Verify in the same file: correction, 3 corrections then repair issue, unavailable valve.

## 2. Setpoint confirmation

- [ ] 2.1 Read the setpoint VTherm last sent, as `tuya_tv02._expected_setpoint` does. Verify with a test using the `vtherm_over_climate` attribute and the fallback.
- [ ] 2.2 Check the reported `temperature` after a delay and send the setpoint again with `climate.set_temperature` when it differs. Verify: reported (no resend), missing (resend), wheel turn with no pending write (no resend).
- [ ] 2.3 Stop after 3 attempts and add a repair issue, cleared when VTherm sends a new setpoint. Verify in the same file.
- [ ] 2.4 Verify that a setpoint under the minimum temperature of the valve is confirmed and not changed, and that no service call touches position or valve state.

## 3. Texts

- [ ] 3.1 Add the translations (setpoint issue) in `translations/en.json`, `fr.json` and `de.json`. Verify with the existing config flow tests.
- [ ] 3.2 Add `docs/quirks/moes_brt100.md` and list the quirk in the README files. State the non-goals and the risks. Verify by reading the page against the spec scenarios.

## 4. Validation

- [ ] 4.1 Run `pytest` and make sure the whole suite passes.
- [ ] 4.2 Ask the author for the answers to the open questions of `design.md` and for a test on his valves. Verify with a comment on issue #14.