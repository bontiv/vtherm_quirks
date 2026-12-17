# Spec Delta

## Purpose
Keep a MOES BRT-100-TRV radiator valve under the control of VTherm by keeping its preset `manual`, by sending a low setpoint when VTherm is off, and by confirming the setpoint written to it, without ever driving the valve position.

## ADDED Requirements

### Requirement: Detection of the valve
The quirk SHALL be offered for a Zigbee2MQTT device whose model or model id is `BRT-100-TRV`, or ends with `(BRT-100-TRV)`. It SHALL NOT be offered on the description `Thermostatic radiator valve` or on the manufacturer alone, and SHALL NOT be offered for a device of another integration.

#### Scenario: Model id of the registry
- **WHEN** a Zigbee2MQTT device has the manufacturer `Moes`, the model `Thermostatic radiator valve` and the model id `BRT-100-TRV`
- **THEN** the quirk is offered for its climate entity

#### Scenario: Older Zigbee2MQTT description
- **WHEN** a Zigbee2MQTT device has the model `Thermostatic radiator valve (BRT-100-TRV)` and no model id
- **THEN** the quirk is offered for its climate entity

#### Scenario: Other Moes valve with the same description
- **WHEN** a Zigbee2MQTT device has the manufacturer `Moes`, the model `Thermostatic radiator valve` and the model id `TV01-ZB` or `TRV801_1`
- **THEN** the quirk is not offered

#### Scenario: Device of ZHA
- **WHEN** a ZHA device has the model `TS0601` and the manufacturer `_TZE200_b6wax7g0`
- **THEN** the quirk is not offered

### Requirement: Preset manual
The quirk SHALL keep the preset of the valve at `manual` in every mode of VTherm, and SHALL set it before the HVAC mode of VTherm is sent. The valve has no HVAC mode `off`, so the quirk SHALL NOT change its mode `heat`.

#### Scenario: Valve leaves manual
- **WHEN** VTherm heats and the valve reports another preset
- **THEN** the quirk sends the preset `manual`

#### Scenario: Valve leaves manual while VTherm is off
- **WHEN** VTherm is off and the valve reports another preset than `manual`
- **THEN** the quirk sends the preset `manual` and does not change the mode or the setpoint

#### Scenario: Wheel turn
- **WHEN** the user turns the wheel and the valve keeps the preset `manual`
- **THEN** the quirk sends no preset

#### Scenario: Preset keeps changing
- **WHEN** the valve leaves `manual` again after three corrections in a row
- **THEN** the quirk stops correcting and reports it in the repairs until VTherm changes mode

#### Scenario: Valve unavailable
- **WHEN** the valve is unavailable
- **THEN** the quirk sends nothing

### Requirement: Off setpoint
When VTherm turns off or goes to sleep, the quirk SHALL send the off setpoint, the option `off_setpoint` (5 °C by default) bounded to the `min_temp` and `max_temp` of the climate entity, before VTherm sends its command. It SHALL keep the mode `heat` and the preset `manual`. A start of Home Assistant with VTherm off counts as turning off, and a valve unavailable then gets it once it is available again. It SHALL NOT write it at any other time, nor the setpoint of VTherm.

#### Scenario: VTherm turns off
- **WHEN** VTherm turns off
- **THEN** the quirk sends the off setpoint, leaves the mode `heat` and the preset `manual`, and confirms the off setpoint

#### Scenario: VTherm goes to sleep
- **WHEN** VTherm goes to sleep
- **THEN** the quirk sends the off setpoint as when VTherm turns off

#### Scenario: Off setpoint outside the limits of the climate entity
- **WHEN** the option `off_setpoint` is under the `min_temp` or above the `max_temp` of the climate entity
- **THEN** the quirk sends the nearest limit

#### Scenario: VTherm heats again
- **WHEN** VTherm leaves off and sends the mode `heat`
- **THEN** the quirk does not write a setpoint and confirms the setpoint VTherm sends again

#### Scenario: Home Assistant starts with VTherm off
- **WHEN** Home Assistant starts or the thermostat is reloaded, VTherm is off, and VTherm sends `off`
- **THEN** the quirk sends the off setpoint once and confirms it

#### Scenario: Valve unavailable when VTherm turns off
- **WHEN** VTherm turns off while the valve is unavailable, and the valve is available again while VTherm is still off
- **THEN** the quirk sends the off setpoint once and confirms it

#### Scenario: VTherm heats again before the valve is back
- **WHEN** VTherm turns off while the valve is unavailable, and heats again before the valve is available
- **THEN** the quirk does not send the off setpoint

#### Scenario: Preset corrected after the schedule of the valve changed the setpoint
- **WHEN** the valve leaves `manual`, its schedule changes the setpoint, and the quirk sets `manual` again
- **THEN** the quirk does not write the setpoint again

#### Scenario: Wheel turn while VTherm is off
- **WHEN** VTherm is off, the off setpoint was confirmed, and the user turns the wheel
- **THEN** the quirk does not write the off setpoint again

### Requirement: Setpoint confirmation
After a setpoint is written to the valve, by VTherm or as the off setpoint, the quirk SHALL check that the valve reports it, and SHALL send it again when it does not, at most three times after the first write. A reported setpoint SHALL match when it differs from the expected one by at most half of the `target_temp_step` of the climate entity.

#### Scenario: Setpoint reported
- **WHEN** the valve reports the setpoint written
- **THEN** the quirk sends nothing more

#### Scenario: Setpoint reported at the step of the valve
- **WHEN** VTherm wrote a setpoint that is not a multiple of the `target_temp_step` of the valve and the valve reports it rounded to that step
- **THEN** the quirk sees it as reported and sends nothing more

#### Scenario: Setpoint missing
- **WHEN** the valve does not report the setpoint written within the waiting delay
- **THEN** the quirk sends the setpoint again

#### Scenario: Wheel turn with no pending write
- **WHEN** the valve reports a new setpoint while no write is pending
- **THEN** the quirk sends nothing

#### Scenario: Setpoint never confirmed
- **WHEN** the setpoint is still not reported after three resends
- **THEN** the quirk stops sending and reports it in the repairs

#### Scenario: Repair cleared
- **WHEN** the setpoint was reported in the repairs and the valve then reports the expected setpoint, or a new setpoint is written
- **THEN** the quirk removes it from the repairs

### Requirement: No valve position control
The quirk SHALL act through the setpoint and the preset only, and SHALL NOT write the position or the state of the valve.

#### Scenario: Valve position changes
- **WHEN** the valve reports a new position
- **THEN** the quirk sends nothing
