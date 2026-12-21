# Spec Delta

## Purpose
Let VTherm give the room temperature to a Danfoss Ally radiator valve in the unit the valve expects, so the valve regulates on the room and not on a value 100 times too low.

## ADDED Requirements

### Requirement: Detection of the valve
The quirk SHALL be offered for a Zigbee2MQTT device whose model or model id is `Ally`, and SHALL NOT be offered for a device of another integration or another model.

#### Scenario: Ally under Zigbee2MQTT
- **WHEN** a Zigbee2MQTT device has the model or model id `Ally`
- **THEN** the quirk is offered for its climate entity

#### Scenario: Other device
- **WHEN** a ZHA device or another Danfoss model is checked
- **THEN** the quirk is not offered

### Requirement: Scaled external temperature
The quirk SHALL write the room temperature of VTherm to the external sensor entity of the valve in hundredths of a degree, rounded to an integer.

#### Scenario: Room at 21 degrees
- **WHEN** the room temperature of VTherm is 21.0 °C
- **THEN** the quirk writes `2100` to the external sensor entity of the valve

#### Scenario: Room at 21.34 degrees
- **WHEN** the room temperature of VTherm is 21.34 °C
- **THEN** the quirk writes `2134`

### Requirement: Refresh of the external temperature
The quirk SHALL write the external temperature again before the valve forgets it, and when the valve reports it reset to `-8000`.

#### Scenario: No change for a long time
- **WHEN** the room temperature has not changed for the refresh delay
- **THEN** the quirk writes the current temperature again

#### Scenario: Valve resets the value
- **WHEN** the valve reports the external sensor as `-8000`
- **THEN** the quirk writes the current room temperature

### Requirement: Repair when the synchronization is enabled
The quirk SHALL raise a repair when the option to synchronize the device internal temperature is enabled in VTherm, and SHALL NOT write the unscaled value itself.

#### Scenario: Synchronization enabled
- **WHEN** the VTherm of the valve has the synchronization of the device temperature enabled
- **THEN** a repair asks the user to disable it

### Requirement: No other writes
The quirk SHALL NOT write the valve position, the setpoint or the HVAC mode.

#### Scenario: Normal operation
- **WHEN** the quirk runs
- **THEN** its only service calls set the external sensor entity
