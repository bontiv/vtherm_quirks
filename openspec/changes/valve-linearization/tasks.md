# Tasks

## 1. Curve function

- [ ] 1.1 Create `custom_components/vtherm_quirks/quirks/_valve_curve.py` with the pure function (two slopes, knee 90, `close_below_demand`) and the parameter check. No Home Assistant import. Verify with `tests/quirks/test_valve_curve.py`: demand 0, 1, `close_below_demand`, 90, 96, 100, above 100, and each constraint violation.

## 2. Mixin, options and core check

- [ ] 2.1 Add `VT_CONF_OPENING_THRESHOLD_DEGREE`, `VT_CONF_AUTO_REGULATION_DTEMP` and `VT_CONF_MIN_OPENING_DEGREES` to `const.py`. Verify by a grep that the values match the keys of versatile_thermostat `const.py`.
- [ ] 2.2 Create `quirks/_valve_linearization.py` with `ValveLinearizationMixin`: the five option fields (no default for the three curve parameters), the validation in `resolve_options`, and `async_before_valve_write` that returns the linearized float or `None`. Verify in `tests/quirks/test_valve_linearization.py`: `none` returns `None`, `expert` returns the curve value, a non finite value returns `None`.
- [ ] 2.3 Implement the neutral core check (effective opening threshold, `max_closing_degree`, per valve entries of the two lists) and its `check_configuration` issues `valve_curve_core_not_neutral` and `valve_curve_invalid`. Verify in the same test file: one case per setting, the regulation threshold raising the threshold, the index of the valve, an unparsable list, and the issue disappearing after the reset.
- [ ] 2.4 Verify the config flow and `describe` accept and refuse the options as the spec says. Verify in `tests/test_quirk_config.py` and `tests/test_descriptors.py` (missing parameter, wrong order, `close_below_demand` out of range, the field list of `sonoff_trv_zbt`, the other quirks without `valve_curve`).

## 3. Sonoff quirks

- [ ] 3.1 Make `SonoffTrvzbQuirk` inherit the mixin and make its hook decide on the linearized value (opening, `_is_closed`, `_slam_target`, handled decision). Verify in `tests/quirks/test_sonoff_trvzb.py`: `min_valve` below and above `pre_open`, open from closed, repair, the final value in `_last_opening`, behavior unchanged in `none` mode.
- [ ] 3.2 Same for `SonoffTrvZbtQuirk`. Verify in `tests/quirks/test_sonoff_trv_zbt.py`: the same cases, plus the recalibration still not hooked and the turn off path unchanged.
- [ ] 3.3 Verify two valves of one VTherm with different options and the manager dispatch by `climate_entity_id`. Verify in `tests/test_manager.py`.
- [ ] 3.4 Verify the hook failure falls back to the core value (exception in the mixin). Verify with a test in `tests/test_manager.py`.

## 4. Texts and documentation

- [ ] 4.1 Add the option labels and descriptions and the two issues in `translations/en.json`, `fr.json` and `de.json`. The description of `valve_curve` recommends `none`, and the one of `min_valve` explains the effect on the slam close. Verify with the existing translation tests and by reading the three files.
- [ ] 4.2 Add a section on the linearization to `docs/quirks/sonoff_trvzb.md` and `docs/quirks/sonoff_trv_zbt.md`: the modes, the parameters, the neutral core settings, the core settings to reset (regulation threshold first), the warning. Verify by reading the pages against the spec scenarios.

## 5. Validation

- [ ] 5.1 Run `pytest` and make sure the whole suite passes.
- [ ] 5.2 Run `openspec validate valve-linearization --strict`.
- [ ] 5.3 Ask the issue author to try the curve on a real Sonoff valve and report. Verify with a comment on issue #13.
