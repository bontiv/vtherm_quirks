# Design

## Context

VTherm `over_climate` with valve regulation (scope `over_climate_valve`) computes an opening degree from the raw demand and writes it to the valve entities. vtherm_api calls `async_before_valve_write(request)` on the feature manager of the plugin before the write. The request holds `climate_entity_id`, `percent_open` (raw demand, 0..100), `opening_degree` (value proposed so far), `requested_opening_degree` (value of the core) and `max_opening_degree`. Returning `ValveWriteDecision(opening_degree=<float>)` changes the value (the core rounds it and clamps it to `0..max_opening_degree`). Returning `None`, raising, timing out or returning an invalid value keeps the core value. The hook is not called for the recalibration, for the initial priming, nor on `over_valve` thermostats (read in `vtherm_api/valve_write.py` of upstream/main).

In this plugin the manager forwards the hook to the quirk bound to `request.climate_entity_id`. Two quirks use it today: `sonoff_trvzb` and `sonoff_trv_zbt`. Both use the hook for the slam close (open to `pre_open`, wait, close), and both read `_last_opening` or `_latest_opening` and `_is_closed()` on the value of the request.

Core behavior verified in the sources of versatile_thermostat (main): `thermostat_climate_valve.py` builds one `UnderlyingValveRegulation` per valve and `opening_degree_algorithm.py` computes `opening = min + (max - min) / (1 - threshold) * (demand - threshold)` for a demand at or above the threshold, else `1 - max_closing`. With threshold 0, min 0 and max 100 the core value is the demand itself.

## Goals / Non-Goals

**Goals:**
- One pure, testable function for the curve, and one mixin that carries the options, the checks and the hook, shared by the two Sonoff quirks.
- Never make the situation worse: when the setup is not understood, the core value is written.

**Non-Goals:**
- `over_valve` (no hook today), the recalibration, the inverse curve, default parameter values, learning the curve.

## Decisions

1. **Algorithm: two-slope static curve of SmartPI** (base: `valve_curve.py` of KipK/vtherm_smartpi at commit 76b0f00). For a demand `d` in 0..100: `d <= 0` gives 0; `0 < d <= 90` (fixed knee, `VALVE_KNEE_DEMAND`) gives `min_valve + d / 90 * (knee_valve - min_valve)`; `d > 90` gives `knee_valve + (d - 90) / 10 * (max_valve - knee_valve)`. Constraint `0 <= min_valve < knee_valve < max_valve <= 100`. Only `apply` is needed, not `invert`. It is a pure function in `quirks/_valve_curve.py`, with no Home Assistant import. Alternative: import SmartPI. Rejected: that integration may not be installed and the function is a few lines.

2. **Scope: only quirks of scope `over_climate_valve`**, through `async_before_valve_write`. Alternative: also `over_valve`. Rejected: the contract says the hook does not cover it. It becomes a future change that needs a new hook in vtherm_api, decided by its owner. Nothing is written in jmcollin78 repositories. The other TRV quirks (Danfoss, Eurotronic, Evohome, Moes, Tuya) drive a setpoint and have nothing to linearize.

3. **Structure: a mixin `ValveLinearizationMixin` above `BaseQuirk`.** `class SonoffTrvzbQuirk(ValveLinearizationMixin, BaseQuirk)`, same for the TRV-ZBT. The mixin carries the options (a function that returns the five schema fields, added to the `options_schema()` of the quirk), the validation (`resolve_options`), the neutral check, `check_configuration` entries and `async_before_valve_write`. Alternative: a helper object called by each quirk. Rejected: the owner chose the mixin, and the issues and options then live in one place.

4. **How the two hooks chain.** The manager calls one method per climate, so the chain is inside the quirk: the quirk hook first calls `await super().async_before_valve_write(request)` (the mixin). The mixin returns `None` (no curve, refused, failure) or a decision with the linearized float. The quirk then rounds it as the core does, and uses that value as `opening` in place of `int(request.opening_degree)`. All of the slam close logic then runs on it: `_is_closed(opening)` (floor `100 - max_closing_degree`, 0 on a neutral core, so the curve value 0 is a close), `previous = _last_opening` (the final value of the last command, set in `async_after_valve_command`), `previous >= pre_open`. Where the quirk returns `None` and the mixin gave a value, it returns the mixin decision. Where it returns its `handled=True` decision, its `opening_degree` is the linearized target. So `_last_opening` always holds a written value, never the raw demand, and `_slam_target` is the linearized close value. The check `previous >= pre_open` is unchanged: with the curve, an open valve is at least `min_valve`. If `min_valve >= pre_open`, `previous < pre_open` is never true for an open valve, so the slam close never runs. That is intended: both mechanisms protect the valve from closing from a small opening (the curve by never driving it between 0 and `min_valve`, the slam by passing through `pre_open`). It is written in the description of the option and no rule links the two options.

5. **Option `valve_curve`: `none` (default) or `expert`.** `none` is the beginner mode: the quirk does nothing and the user relies on the min and max opening degrees of the core. Encouraged, because a wrong curve breaks the demand to power relation. `expert` adds `min_valve`, `knee_valve`, `max_valve` and `close_below_demand`. The three curve parameters have no default (7/15/100 of SmartPI suit one valve): the user types them, so they are `vol.Optional` without default, and `resolve_options` rejects an `expert` configuration where they are missing or break the constraint. `close_below_demand` (percent, `0 <= x < 90`): a valve must not be driven between 0 and `min_valve` (loss of calibration risk), and a demand that toggles between 0 and 1 % would hop between 0 and `min_valve`. Below it the opening stays 0, at or above it the unchanged formula applies (so the value just above the threshold is slightly above `min_valve`, never below). The options use the conventions of `quirk-options-descriptors`: number selectors in box mode (percent), a select with a `translation_key` for the mode, labels in `config.step.options.data` and descriptions in `data_description` of en, fr and de.

6. **Per valve.** A quirk instance is per underlying climate and has its own options. The hook request carries `climate_entity_id`, and the manager already dispatches to the quirk of that climate. Several valves of one VTherm therefore have their own curve, or none.

7. **The core must be neutral, otherwise the curve is refused.** Neutral means, in the stored config entry (`runtime.entry_infos`):
   - `opening_threshold_degree` effective value 0. The core does `max(opening_threshold_degree, auto_regulation_dtemp)` in memory when it builds the valves, so the quirk computes the same maximum from the two stored keys (versatile_thermostat#2311; recipe of KipK: regulation threshold 0 first, opening threshold 0).
   - `max_closing_degree` 100.
   - `min_opening_degrees` empty or 0 at `underlying_index`.
   - `max_opening_degrees` empty or 100 at `underlying_index`.
   The keys are copied in `const.py` like the other `VT_CONF_` keys: `VT_CONF_OPENING_THRESHOLD_DEGREE`, `VT_CONF_AUTO_REGULATION_DTEMP`, `VT_CONF_MIN_OPENING_DEGREES` (the quirks already have `VT_CONF_MAX_CLOSING_DEGREE` and `VT_CONF_MAX_OPENING_DEGREES`). The two lists are strings with comma separated integers; a missing entry is neutral (the core takes 0 and the entity max), an entry that does not parse is not neutral. Not neutral: the hook returns `None` (the core value is written) and `check_configuration` raises the issue `valve_curve_core_not_neutral` with the setting to reset in the placeholders. The invalid parameters case behaves the same with the issue `valve_curve_invalid`. Refusing is preferred to a silent fix because the core computed value would be applied on top of the curve and break the demand to power relation (versatile_thermostat#2366).

   **Answer verified in the core: per valve or per VTherm?**
   - `opening_threshold_degree`: one value for the whole VTherm (`thermostat_climate_valve.py`: `self._opening_threshold_degree`, an `int` attribute set from `config_entry` and passed to each `UnderlyingValveRegulation`). The `max(.., regulation_threshold)` is applied to it inside the loop over the valves, so it is shared.
   - `max_closing_degree`: one value for the whole VTherm (same file, same way).
   - `min_opening_degrees` and `max_opening_degrees`: strings with comma separated values, one per valve (index of the underlying; a missing entry gives 0 for the min and the `max` attribute of the opening entity, or 100, for the max).
   `config_schema.py` declares the four keys as single values (`opening_threshold_degree` default 0, `max_closing_degree` default 100, the two lists strings default empty). So the first two are checked on the whole VTherm, the last two at the index of the valve.

8. **Interplay with the repair and the recalibration.** `requested_opening_degree` keeps the core value, `async_after_valve_command` receives the final value, and a repair goes through the hook again with the same curve (the curve depends only on the raw demand, so it is idempotent). The recalibration is not hooked (full stroke, by design); the existing handling of `CAUSE_RECALIBRATION` in the Sonoff quirks is unchanged.

9. **Failure handling.** The mixin wraps the computation: a non finite value, or a failure, returns `None` and logs. An exception or a timeout of the hook is already handled by the manager and by the core.

10. **The curve input is `percent_open`**, the raw demand, not `opening_degree`: the latter may already have been changed by the core (threshold, min, max) and by a plugin earlier in the chain. In a neutral core they are equal up to rounding.

## Risks / Trade-offs

- [A wrong curve breaks the demand to power relation] → default `none`, a warning in the option description and documentation, no default parameter values.
- [The core changes how it builds the effective threshold] → the neutral check reads the stored keys; the test of the check is the place to follow it; the issue message tells the user what to reset.
- [Entity max of the valve below 100 with an empty `max_opening_degrees`] → the core then scales to the entity max; the quirk treats an empty list as neutral as the owner decided. The two target valves have a max of 100.
- [Nothing is tested on real hardware] → implementation starts only after the owner comments or puts the label `ready` on the PR; a test on a real Sonoff valve is part of the last task.
- [The hook becomes a place where a value differs from the one the core records] → `requested_opening_degree` and `written_by_plugin` of the contract already cover it; the Sonoff quirks only use the final value.

## Migration Plan

Existing configurations have no `valve_curve` option, so they get `none` and behave as before. No data migration. Rollback: set `valve_curve` to `none`, or remove the quirk.

## Open questions

- Whether a future vtherm_api hook for `over_valve` will pass the same request shape. Decided later, with the owner of vtherm_api; it does not change this change.
- Whether `min_valve` should warn when it is below the physical opening where the valve starts to flow. Not decided: left to the user and to the documentation.
