# Tasks

## 1. Quirk

- [x] 1.1 Create `quirks/moes_brt100.py` with `quirk_id = "moes_brt100"`, title `Moes BRT-100-TRV (Zigbee2MQTT)`, type `climate`, scope `over_climate`, no entity role, based on `TuyaPresetQuirk`. Verify with `tests/test_registry.py` (discovered, compatible with over_climate only).
- [x] 1.2 Implement `match_device`: Zigbee2MQTT device (`is_z2m`) whose model or model id is `BRT-100-TRV` or ends with `(BRT-100-TRV)`, never on the description or the manufacturer. Verify in `tests/quirks/test_moes_brt100.py` with fake registry entries: the author's entry (`Moes`, `Thermostatic radiator valve`, `BRT-100-TRV`), the older description, a ZHA device (`TS0601`, `_TZE200_b6wax7g0`), and the Moes TV01-ZB and TRV801_1 with the same description (not offered). Add cross tests: the author's entry is matched neither by `tuya_tv02` nor by `moes_trv601`.
- [x] 1.3 Implement the target preset `manual` in every mode of VTherm, without changing the mode `heat`. Verify in the same file: correction, correction while VTherm is off, 3 corrections then repair issue, unavailable valve, wheel turn that keeps `manual` (no preset sent).

## 2. Off setpoint

- [x] 2.1 Add the option `off_setpoint` (number, °C, default 5) to `options_schema`. Verify with the config flow tests and a test of `resolve_options`.
- [x] 2.2 In `async_before_underlying_hvac_mode`, for `off` and `sleep`, send the off setpoint bounded to `min_temp` and `max_temp` with `climate.set_temperature`, and start its confirmation. Verify: off and sleep send it, a value outside the limits is bounded, the mode and the preset are not changed, written once when HA starts with VTherm off (first hook without previous mode), written once when the valve comes back after an off sent while it was unavailable, no write after a wheel turn while off.
- [x] 2.3 When the hook announces `heat` after off, write nothing and confirm `last_sent_temperature`. Verify with a test where the valve still reports the off setpoint at the check (resend) and one where VTherm resent its setpoint (no resend).

## 3. Setpoint confirmation

- [x] 3.1 Read the setpoint VTherm last sent, as `tuya_tv02._expected_setpoint` does, and listen to the state of the VTherm entity to see `last_sent_temperature` change. Without that value, nothing is confirmed: the target of VTherm is not a fallback, so a wheel turn is never corrected. Verify with tests using the `vtherm_over_climate` attribute and without it.
- [x] 3.2 Start a pending write when `last_sent_temperature` changes, when the hook announces a mode, or when the quirk writes the off setpoint. After `SETPOINT_CONFIRM_DELAY` (30 s), compare the reported `temperature` and send the expected value again when it differs. Verify: reported (no resend), missing (resend), wheel turn with no pending write (no resend).
- [x] 3.3 Compare with a tolerance of half of `target_temp_step`, inclusive, 0.25 when it is missing. Verify: a 19.5 setpoint reported as 19 or 20 causes no resend, a lost write from 19 to 20 causes one.
- [x] 3.4 Stop after `MAX_SETPOINT_RESENDS` (3) resends and add the repair issue `setpoint_not_confirmed`, cleared by a new pending write or when the valve reports the expected value. Verify in the same file.
- [x] 3.5 Verify that no service call touches position or valve state.

## 4. Texts

- [x] 4.1 Add the translations of the option `off_setpoint` and of the issue `setpoint_not_confirmed` in `translations/en.json`, `fr.json` and `de.json`. Verify with the existing config flow tests.
- [x] 4.2 Add `docs/quirks/moes_brt100.md` and list the quirk in the README files. State the non-goals and the risks: the `off` command of VTherm refused by the valve, Follow Device Changes and the off setpoint, wheel turns of one step, automations that already send a fallback setpoint. Verify by reading the page against the spec scenarios.

## 5. Validation

- [x] 5.1 Run `pytest` and make sure the whole suite passes.
- [ ] 5.2 Ask the author to test the beta on his 2 valves (he offered, with his own protections kept), and to report open questions 1, 3, 4 and 5 of `design.md`: registry values, rounding of a half-degree setpoint, bounding to the limits of the valve, off setpoint taken by Follow Device Changes. Verify with a comment on issue #14.
