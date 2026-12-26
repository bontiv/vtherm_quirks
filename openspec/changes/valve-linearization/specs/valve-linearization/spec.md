# valve-linearization Specification

## Purpose
Let the quirks of thermostatic radiator valves turn the demand of VTherm into an opening degree that follows the real flow of the valve, with a two-slope curve set by the user, and never apply it when the setup would break the relation between the demand and the power.

## ADDED Requirements

### Requirement: Curve mode option
The quirks `sonoff_trvzb` and `sonoff_trv_zbt` SHALL have an option `valve_curve` with the values `none` (default) and `expert`. In `none` mode the quirk SHALL leave the opening degree of the core unchanged. The description of the option and the documentation SHALL recommend `none` and warn that a wrong curve breaks the relation between the demand and the power. In `none` mode the user relies on the min and max opening degrees of the core.

#### Scenario: Default mode
- **WHEN** a quirk is configured without the option `valve_curve`
- **THEN** its value is `none` and the valve is written with the value computed by the core, as before this change

#### Scenario: None mode ignores the curve parameters
- **WHEN** `valve_curve` is `none` and curve parameters are stored
- **THEN** the hook returns no change and no repair issue about the core settings or the parameters is raised

### Requirement: Two-slope curve
In `expert` mode the quirk SHALL compute the opening from the raw demand `d` (0 to 100 %, the `percent_open` of the request, not the value already computed by the core) with: `0` when `d <= 0`; `min_valve + d / 90 * (knee_valve - min_valve)` when `0 < d <= 90`; `knee_valve + (d - 90) / 10 * (max_valve - knee_valve)` when `d > 90`. The knee at a demand of 90 % is fixed. The result is given to the core, which rounds and clamps it.

#### Scenario: Curve values
- **WHEN** `min_valve` is 7, `knee_valve` 15, `max_valve` 100 and `close_below_demand` 2
- **THEN** a demand of 0 gives 0, 1 gives 0, 2 gives about 7.2 (written 7), 90 gives 15, 96 gives 66 and 100 gives 100

#### Scenario: Demand above 100
- **WHEN** the demand is above 100
- **THEN** the value is limited to `max_valve`

### Requirement: Close below a demand
The option `close_below_demand` (percent, at least 0 and strictly below 90) SHALL keep the opening at 0 for a demand strictly below it. At or above it the curve applies. The valve SHALL NOT be driven to an opening between 0 and `min_valve`.

#### Scenario: Small demand
- **WHEN** `close_below_demand` is 2 and the demand goes from 0 to 1 % and back
- **THEN** the opening stays 0 and does not hop between 0 and `min_valve`

#### Scenario: Threshold of 0
- **WHEN** `close_below_demand` is 0
- **THEN** only a demand of 0 gives an opening of 0

### Requirement: Curve parameters have no default
The options `min_valve`, `knee_valve` and `max_valve` (percent) SHALL have no default value and SHALL be typed by the user in `expert` mode. They SHALL satisfy `0 <= min_valve < knee_valve < max_valve <= 100`. The config flow SHALL refuse options that do not.

#### Scenario: Missing parameter
- **WHEN** `valve_curve` is `expert` and one of the three parameters is missing
- **THEN** the config flow refuses the options with an error on that field

#### Scenario: Wrong order
- **WHEN** `knee_valve` is lower than or equal to `min_valve`, or `max_valve` is lower than or equal to `knee_valve`
- **THEN** the config flow refuses the options

#### Scenario: Wrong close threshold
- **WHEN** `close_below_demand` is negative or 90 or more
- **THEN** the config flow refuses the options

### Requirement: Invalid stored parameters refuse the curve
When the stored parameters are invalid at run time (stored by an older version or edited by hand), the quirk SHALL NOT apply the curve, SHALL leave the value of the core, and SHALL report the repair issue `valve_curve_invalid`, which names the faulty parameter.

#### Scenario: Stored parameters invalid
- **WHEN** `valve_curve` is `expert` and `knee_valve` is below `min_valve` in the stored options
- **THEN** the hook returns no change and `check_configuration` includes `valve_curve_invalid`

### Requirement: The core settings must be neutral
The curve SHALL only be applied while the VTherm settings that shape the opening are neutral: effective opening threshold 0, `max_closing_degree` 100, and for the valve of the quirk `min_opening_degrees` empty or 0 and `max_opening_degrees` empty or 100. The effective threshold includes `auto_regulation_dtemp`. Otherwise the quirk SHALL keep the core value and report the repair issue `valve_curve_core_not_neutral`, naming the setting to reset.

#### Scenario: Neutral core
- **WHEN** the opening threshold is 0, the regulation threshold is 0, the max closing degree is 100 and the min and max opening degrees are empty
- **THEN** the curve is applied

#### Scenario: Opening threshold set
- **WHEN** `opening_threshold_degree` is 5
- **THEN** the core value is written and the issue `valve_curve_core_not_neutral` names `opening_threshold_degree`

#### Scenario: Threshold raised by the regulation threshold
- **WHEN** `opening_threshold_degree` is 0 and `auto_regulation_dtemp` is 0.5
- **THEN** the effective threshold is not 0, the curve is refused, and the issue tells to set the regulation threshold to 0

#### Scenario: Max closing degree
- **WHEN** `max_closing_degree` is 80
- **THEN** the core value is written and the issue names `max_closing_degree`

#### Scenario: Min or max opening degrees
- **WHEN** `min_opening_degrees` is `5,5` or `max_opening_degrees` is `80,100` and the quirk is bound to the first valve
- **THEN** the curve is refused for that valve and the issue names the setting

#### Scenario: Setting becomes neutral
- **WHEN** the user resets the faulty setting and the configuration is checked again
- **THEN** the issue disappears and the curve applies from the next valve command

### Requirement: One curve per valve
Each quirk instance, bound to one underlying climate, SHALL use its own options. The request carries the climate entity of the valve and only the quirk of that climate SHALL answer. The entries of `min_opening_degrees` and `max_opening_degrees` SHALL be read at the index of the valve of the quirk.

#### Scenario: Two valves, two curves
- **WHEN** a VTherm has two valves, the first with `min_valve` 7, `knee_valve` 15 and the second with `min_valve` 12, `knee_valve` 20, both with `max_valve` 100, and both get a demand of 45 %
- **THEN** the first is written 11 (7 + 45 / 90 × 8 = 11) and the second 16 (12 + 45 / 90 × 8 = 16)

#### Scenario: One valve linearized
- **WHEN** the first valve is in `expert` mode and the second in `none` mode
- **THEN** the first is linearized and the second gets the value of the core

#### Scenario: Index of the valve
- **WHEN** `min_opening_degrees` is `0,5`
- **THEN** the quirk of the first valve sees a neutral core and the quirk of the second valve does not

### Requirement: Chain with the slam close of the Sonoff quirks
The linearization SHALL run first inside the hook of the quirk, and the slam close logic SHALL then decide on the linearized value. The value the quirk records as the last opening SHALL be the final value written. When `min_valve` is at least `pre_open`, no open valve is below `pre_open`, so the slam close never runs; this is intended (both protect the valve from closing from a small opening) and SHALL be written in the description of the option, with no rule that links the two options.

#### Scenario: Close with min_valve below pre_open
- **WHEN** `min_valve` is 5, `pre_open` is 10, the last opening is 5 and the demand falls below `close_below_demand`
- **THEN** the linearized value is 0, the valve closes from an opening below `pre_open` and the slam close runs as it does without the curve

#### Scenario: Close with min_valve at or above pre_open
- **WHEN** `min_valve` is 12, `pre_open` is 10 and the demand falls below `close_below_demand`
- **THEN** the previous opening is at least 12, the slam close does not run and the core writes the close

#### Scenario: Open from closed
- **WHEN** the valve is closed and the demand rises to `close_below_demand` or more
- **THEN** the linearized value is written with no slam close

### Requirement: Failure leaves the core value
When the computation fails or gives a value that is not a finite number, the hook SHALL return no change and the core SHALL write its own value. An exception or a timeout of the hook has the same effect (contract of vtherm_api).

#### Scenario: Not a number
- **WHEN** the curve gives a value that is not finite
- **THEN** the hook returns no change and the failure is logged

#### Scenario: Exception in the hook
- **WHEN** the hook raises
- **THEN** the manager logs it and the core value is written

### Requirement: Interplay with the repair and the recalibration
`requested_opening_degree` SHALL stay the value the core computed. A repair of the core goes through the hook again and gets the same curve. `async_after_valve_command` SHALL receive the final value. The recalibration of the valve SHALL NOT be hooked: it travels the whole stroke.

#### Scenario: Repair
- **WHEN** the core repairs a valve whose opening differs from the last value sent
- **THEN** the hook computes the linearized value again from the demand, and the repair uses it

#### Scenario: After the command
- **WHEN** a linearized value is written
- **THEN** the command seen by `async_after_valve_command` holds the final value and `requested_opening_degree` holds the value of the core

#### Scenario: Recalibration
- **WHEN** the valve is recalibrated
- **THEN** the hook is not called and the full stroke is written

### Requirement: Other thermostat types are untouched
The linearization SHALL NOT apply to `over_valve` thermostats, which the hook does not cover, nor to the quirks that drive a setpoint.

#### Scenario: over_valve
- **WHEN** a VTherm is of type `over_valve`
- **THEN** no valve is linearized by this plugin

#### Scenario: Setpoint quirks
- **WHEN** the descriptor of `danfoss_ally`, `eurotronic_trv`, `honeywell_evohome`, `moes_brt100`, `moes_trv601` or `tuya_tv02` is asked
- **THEN** it has no `valve_curve` option
