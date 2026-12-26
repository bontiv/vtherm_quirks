# Proposal

## Why

A thermostatic radiator valve does not open in proportion to the command it receives: it lets water through only above a first opening, and most of the flow is reached well before 100 %. Versatile Thermostat (VTherm) sends an opening degree equal to the regulation demand, so the relation between the demand and the heat output is not linear. SmartPI solves this with a two-slope curve (`valve_curve.py` of KipK/vtherm_smartpi), but only for its own algorithm. Issue #13 asks for the same curve in the quirks that drive a TRV, whatever the regulation algorithm.

Related upstream items: jmcollin78/versatile_thermostat#2311 (open: the opening threshold is raised to the regulation threshold, which breaks a linearized valve) and #2366 (closed: SmartPI linearization is incompatible with a custom `max_closing_degree` or `opening_threshold_degree`). The PR linked from issue #13 (versatile_thermostat#2312) is about the restart mode and has no relation with linearization; this change does not rely on it.

## What Changes

- Add a shared mixin that gives a quirk the option `valve_curve` (`none` by default, or `expert`) and, in `expert` mode, the options `min_valve`, `knee_valve`, `max_valve` and `close_below_demand`.
- In `expert` mode, the quirk changes the opening degree that VTherm is about to write: the raw demand goes through the two-slope curve of SmartPI (knee fixed at a demand of 90 %).
- The curve is applied only when the core settings of VTherm are neutral (no opening threshold, no max closing degree, no min or max opening degree for this valve). Otherwise the quirk keeps the core value and a repair issue names the setting to reset.
- Invalid curve parameters are refused the same way (core value kept, repair issue), and refused by the config flow when they are saved.
- Apply the mixin to `sonoff_trvzb` and `sonoff_trv_zbt`, the two quirks of scope `over_climate_valve`.
- Add translations (en, fr, de), documentation and tests.
- The other quirks (Danfoss, Eurotronic, Evohome, Moes, Tuya) drive a setpoint: there is no valve opening to linearize, nothing changes for them.

## Out of scope

- `over_valve` thermostats. The vtherm_api hook `async_before_valve_write` does not cover them. Supporting them needs a new hook in vtherm_api, which is the decision of its owner. Future change.
- The recalibration of the valve (it must travel the full stroke, by design).
- An inverse curve and automatic learning of the curve parameters.
- Default values for the curve parameters: they depend on the valve and the user types them.

## Capabilities

### New Capabilities
- `valve-linearization`: the optional two-slope opening curve of the TRV quirks, its options, when it is applied or refused, and how it chains with the other hook logic of the quirk.

### Modified Capabilities
- `quirk-options-descriptors`: the example of a quirk with options lists the new option fields of `sonoff_trv_zbt`.

## Impact

- New modules `custom_components/vtherm_quirks/quirks/_valve_curve.py` (pure function, no Home Assistant import) and `quirks/_valve_linearization.py` (mixin).
- `quirks/sonoff_trvzb.py` and `quirks/sonoff_trv_zbt.py`: inherit the mixin, their hook decides on the linearized value.
- `const.py`: copies of the core keys `opening_threshold_degree`, `auto_regulation_dtemp` and `min_opening_degrees` (`max_closing_degree` and `max_opening_degrees` already exist).
- `translations/en.json`, `fr.json`, `de.json`: options, descriptions, two repair issues.
- `docs/quirks/sonoff_trvzb.md`, `docs/quirks/sonoff_trv_zbt.md`, tests.
- No new dependency. Nothing is tested on real hardware yet.
