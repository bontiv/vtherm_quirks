# Spec Delta

## Purpose
Keep a MOES BRT-100-TRV radiator valve under the control of VTherm by keeping its preset `manual` and by confirming the setpoint written to it, without ever driving the valve position.

## ADDED Requirements

### Requirement: Detection of the valve
The quirk SHALL be offered for a device whose model or model id is `BRT-100-TRV`, or whose model is `TS0601` with the manufacturer `_TZE200_b6wax7g0`. It SHALL be offered for Zigbee2MQTT devices only.

#### Scenario: Model name
- **WHEN** a device has the model `BRT-100-TRV`
- **THEN** the quirk is offered for its climate entity

#### Scenario: Model id of the registry
- **WHEN** a device has the manufacturer `Moes`, the model `Thermostatic radiator valve` and the model id `BRT-100-TRV`
- **THEN** the quirk is offered for its climate entity

#### Scenario: Generic Tuya model with the known manufacturer
- **WHEN** a device has the model `TS0601` and the manufacturer `_TZE200_b6wax7g0`
- **THEN** the quirk is offered for its climate entity

#### Scenario: Generic Tuya model with another manufacturer
- **WHEN** a device has the model `TS0601` and a manufacturer that is not `_TZE200_b6wax7g0`
- **THEN** the quirk is not offered

### Requirement: Preset manual
The quirk SHALL keep the preset of the valve at `manual`, while VTherm heats and while VTherm is off, and SHALL set it before the HVAC mode of VTherm is sent. The valve has no HVAC mode `off`, so the quirk SHALL NOT change its mode `heat`.

#### Scenario: Valve leaves manual
- **WHEN** VTherm heats and the valve reports another preset
- **THEN** the quirk sends the preset `manual`

#### Scenario: Valve leaves manual while VTherm is off
- **WHEN** VTherm is off and the valve reports another preset than `manual`
- **THEN** the quirk sends the preset `manual` and does not change the mode or the setpoint

#### Scenario: Wheel turn
- **WHEN** the user turns the wheel and the valve keeps the preset `manual`
- **THEN** the quirk sends no preset and does not correct the new setpoint

#### Scenario: Preset keeps changing
- **WHEN** the valve leaves `manual` again after three corrections in a row
- **THEN** the quirk stops correcting and reports it in the repairs until VTherm changes mode

#### Scenario: Valve unavailable
- **WHEN** the valve is unavailable
- **THEN** the quirk sends nothing

### Requirement: Setpoint confirmation
After a setpoint is written to the valve, the quirk SHALL check that the valve reports it, and SHALL send it again when it does not.

#### Scenario: Setpoint reported
- **WHEN** the valve reports the setpoint VTherm wrote
- **THEN** the quirk sends nothing more

#### Scenario: Setpoint reported at the step of the valve
- **WHEN** VTherm wrote a setpoint that is not a multiple of the `target_temp_step` of the valve and the valve reports it rounded to that step
- **THEN** the quirk sees it as reported and sends nothing more

#### Scenario: Setpoint missing
- **WHEN** the valve does not report the setpoint VTherm wrote within the waiting delay
- **THEN** the quirk sends the setpoint again

#### Scenario: Setpoint never confirmed
- **WHEN** the setpoint is still not reported after the maximum number of attempts
- **THEN** the quirk stops sending and reports it in the repairs until VTherm sends a new setpoint

### Requirement: Low setpoint stands for off
The quirk SHALL NOT expect an HVAC mode `off` from the valve, which exposes only `heat`, and SHALL NOT block or change a low setpoint sent by VTherm, such as the fallback setpoint (5 °C in the author's setup) sent when VTherm is off.

#### Scenario: Setpoint below the minimum temperature of the valve
- **WHEN** VTherm sends a setpoint below the minimum temperature of the valve
- **THEN** the quirk leaves it as it is and confirms it like any other setpoint

#### Scenario: VTherm off with a fallback setpoint
- **WHEN** VTherm is off and sends a fallback setpoint, with the valve in mode `heat` and preset `manual`
- **THEN** the quirk leaves the mode and the preset as they are and confirms the fallback setpoint

### Requirement: No valve position control
The quirk SHALL act through the setpoint and the preset only, and SHALL NOT write the position or the state of the valve.

#### Scenario: Valve position changes
- **WHEN** the valve reports a new position
- **THEN** the quirk sends nothing