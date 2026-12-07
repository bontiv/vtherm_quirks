# Spec Delta

## Purpose
Keep a Honeywell Evohome zone out of its 5 °C frost-protection state while VTherm regulates it, so that the zone does not switch between HVAC modes `off` and `heat`.

## ADDED Requirements

### Requirement: Floor on the regulated temperature
When VTherm computes a regulated temperature for an underlying handled by the quirk, the temperature sent to that underlying SHALL NOT be lower than the configured minimum.

#### Scenario: Regulation asks for less than the minimum
- **WHEN** the quirk is configured with a minimum of 6 °C and VTherm computes a regulated temperature of 5 °C
- **THEN** the underlying receives 6 °C and stays in HVAC mode `heat`

#### Scenario: Regulation asks for more than the minimum
- **WHEN** the minimum is 6 °C and VTherm computes 21 °C
- **THEN** the underlying receives 21 °C unchanged

#### Scenario: Target temperature of VTherm
- **WHEN** the user sets the VTherm target to 5 °C
- **THEN** VTherm still shows 5 °C as its target and only the temperature sent to the underlying is raised

### Requirement: Explicit off is respected
The quirk SHALL NOT change the HVAC mode of the underlying, and SHALL NOT raise any temperature when VTherm itself is off.

#### Scenario: VTherm is turned off
- **WHEN** the user switches VTherm to `off`
- **THEN** the quirk sends no temperature and does not interfere with the `off` command

### Requirement: Configurable minimum
The minimum SHALL be an option of the quirk, defaulting to 6 °C, and SHALL reject values below 5.5 °C or above the maximum temperature accepted by the underlying.

#### Scenario: Default value
- **WHEN** the quirk is added without changing its options
- **THEN** the minimum is 6 °C

#### Scenario: Invalid value
- **WHEN** the user enters 5 °C
- **THEN** the config flow refuses the value

### Requirement: Detection of Evohome zones
The quirk SHALL be proposed for climate entities of a Honeywell Evohome zone provided by RAMSES CC, and SHALL be selectable by hand for any other `over_climate` underlying.

#### Scenario: RAMSES CC zone
- **WHEN** a VTherm over climate uses a zone of the RAMSES CC integration
- **THEN** the quirk `honeywell_evohome` is proposed

#### Scenario: Other thermostat
- **WHEN** the underlying is not a RAMSES CC device
- **THEN** the quirk is not proposed automatically

### Requirement: Scope limited to over_climate
The quirk SHALL apply only to VTherm of type `over_climate`.

#### Scenario: Switch thermostat
- **WHEN** the VTherm is `over_switch`
- **THEN** the quirk is not offered
