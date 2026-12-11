# Spec Delta

## Purpose
Keep a MOES BRT-100-TRV radiator valve under the control of VTherm by keeping its preset `manual` and by confirming the setpoint written to it, without ever driving the valve position.

## ADDED Requirements

### Requirement: Detection of the valve
The quirk SHALL be offered for a device whose model is `BRT-100-TRV`, or whose model is `TS0601` with the manufacturer `_TZE200_b6wax7g0`.

#### Scenario: Model name
- **WHEN** a device has the model `BRT-100-TRV`
- **THEN** the quirk is offered for its climate entity

#### Scenario: Generic Tuya model with the known manufacturer
- **WHEN** a device has the model `TS0601` and the manufacturer `_TZE200_b6wax7g0`
- **THEN** the quirk is offered for its climate entity

#### Scenario: Generic Tuya model with another manufacturer
- **WHEN** a device has the model `TS0601` and a manufacturer that is not `_TZE200_b6wax7g0`
- **THEN** the quirk is not offered

### Requirement: Preset manual
While VTherm heats, the quirk SHALL keep the preset of the valve at `manual`, and SHALL set it before the HVAC mode of VTherm is sent.

#### Scenario: Valve leaves manual
- **WHEN** VTherm heats and the valve reports another preset
- **THEN** the quirk sends the preset `manual`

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

#### Scenario: Setpoint missing
- **WHEN** the valve does not report the setpoint VTherm wrote within the waiting delay
- **THEN** the quirk sends the setpoint again

#### Scenario: Setpoint never confirmed
- **WHEN** the setpoint is still not reported after the maximum number of attempts
- **THEN** the quirk stops sending and reports it in the repairs until VTherm sends a new setpoint

### Requirement: Low setpoint stands for off
The quirk SHALL NOT expect an HVAC mode `off` from the valve, which exposes only `heat`, and SHALL NOT block or change a low setpoint sent by VTherm.

#### Scenario: Setpoint below the minimum temperature of the valve
- **WHEN** VTherm sends a setpoint below the minimum temperature of the valve
- **THEN** the quirk leaves it as it is and confirms it like any other setpoint

### Requirement: No valve position control
The quirk SHALL act through the setpoint and the preset only, and SHALL NOT write the position or the state of the valve.

#### Scenario: Valve position changes
- **WHEN** the valve reports a new position
- **THEN** the quirk sends nothing