# Spec Delta

## Purpose
Let VTherm give the room temperature to a Danfoss Ally radiator valve in the unit the valve expects, so the valve regulates on the room and not on a value 100 times too low.

## ADDED Requirements

### Requirement: Detection of the valve
The quirk SHALL be offered for a Zigbee2MQTT device whose model is `014G2461` (Danfoss Ally thermostat), `014G2463` (Danfoss white-label) or `701721` (Popp), or whose Zigbee model id is `eTRV0100`, `eTRV0101`, `eTRV0103`, `eT093WRO` or `eT093WRG`. The comparison SHALL ignore case, and a model written as `<description> (<model>)` SHALL match too. The quirk SHALL NOT be offered for a device of another integration or another model.

#### Scenario: Ally under Zigbee2MQTT by model id
- **WHEN** a Zigbee2MQTT device has the model id `eTRV0100`, `eTRV0101`, `eTRV0103`, `eT093WRO` or `eT093WRG`
- **THEN** the quirk is offered for its climate entity

#### Scenario: Ally under Zigbee2MQTT by model
- **WHEN** a Zigbee2MQTT device has the model `014G2461`, `014G2463` or `701721`
- **THEN** the quirk is offered for its climate entity

#### Scenario: Other device
- **WHEN** a ZHA device, a device with another model and model id, or a device whose model is only named `Ally` is checked
- **THEN** the quirk is not offered

### Requirement: Scaled external temperature
The quirk SHALL write the current room temperature of the VTherm (the value `current_temperature` of the thermostat runtime, not the setpoint and not the `local_temperature` of the valve) to the external sensor entity of the valve in hundredths of a degree, rounded to an integer. The written value SHALL stay within `-7999` to `3500`.

#### Scenario: Room at 21 degrees
- **WHEN** the room temperature of VTherm is 21.0 °C
- **THEN** the quirk writes `2100` to the external sensor entity of the valve

#### Scenario: Room at 21.34 degrees
- **WHEN** the room temperature of VTherm is 21.34 °C
- **THEN** the quirk writes `2134`

#### Scenario: Room above the upper limit
- **WHEN** the room temperature of VTherm is 36.0 °C
- **THEN** the quirk writes `3500`

### Requirement: Unknown room temperature
The quirk SHALL NOT write the external sensor entity of the valve when the current room temperature of the VTherm is unknown or unavailable. It SHALL NOT write `-8000` or `0` in its place.

#### Scenario: Temperature unknown at a refresh
- **WHEN** the refresh delay ends and the current room temperature of VTherm is unknown or unavailable
- **THEN** the quirk writes nothing, and writes again at the next refresh or change once the temperature is known

### Requirement: Write at startup
The quirk SHALL write the scaled room temperature once when it starts, only when the current room temperature of the VTherm is known. When the temperature is unknown or unavailable at startup, the quirk SHALL write nothing at startup, and the refresh and change rules apply later. The startup write SHALL follow the same bounds as every other write.

#### Scenario: Temperature available at start
- **WHEN** the quirk starts and the room temperature of VTherm is 21.0 °C
- **THEN** the quirk writes `2100` once, without waiting for a change or for the refresh delay

#### Scenario: Temperature unavailable at start
- **WHEN** the quirk starts and the room temperature of VTherm is unknown or unavailable
- **THEN** the quirk writes nothing at startup, not `0` and not `-8000`, and writes once the temperature is known, at the next change or refresh

### Requirement: Never disable the external sensor
The value `-8000` means "disabled" for the valve. The quirk SHALL NOT write `-8000` itself. A room temperature whose scaled value is below `-7999` SHALL NOT be written: the quirk skips that write, because such a reading is a sensor fault and a clamped value would make the valve regulate on false data. The valve then falls back to its own sensor when it forgets the value.

#### Scenario: Value below the lower bound
- **WHEN** the room temperature of VTherm is -85.0 °C, which scales to `-8500`
- **THEN** the quirk writes nothing

#### Scenario: Value at the lower bound
- **WHEN** the room temperature of VTherm is -79.99 °C
- **THEN** the quirk writes `-7999`

### Requirement: Refresh of the external temperature
The quirk SHALL write the external temperature again every 25 minutes after its last write, which is before the valve forgets it (35 minutes in Room Sensor Mode, 3 hours in Auto Offset Mode), and when the valve reports it reset to `-8000`.

#### Scenario: No change for a long time
- **WHEN** the room temperature has not changed for 25 minutes after the last write
- **THEN** the quirk writes the current temperature again

#### Scenario: Valve resets the value
- **WHEN** the valve reports the external sensor as `-8000`
- **THEN** the quirk writes the current room temperature, scaled as above, and writes nothing when that temperature is unknown

### Requirement: Write on a change of the room temperature
The quirk SHALL write the scaled room temperature when it changed by 0.1 °C or more since the last value written, and SHALL NOT write twice within 5 minutes because of a change. A change that comes within the 5 minutes SHALL be written when they end, with the temperature at that time. The 5 minutes is the figure of Room Sensor Mode; the quirk does not read `radiator_covered`.

#### Scenario: Change of 0.1 degree
- **WHEN** the room temperature of VTherm changes by 0.1 °C or more since the last write, and the last write is 5 minutes old or more
- **THEN** the quirk writes the new scaled value

#### Scenario: Two changes within 5 minutes
- **WHEN** the room temperature changes by 0.1 °C or more less than 5 minutes after a write
- **THEN** the quirk writes nothing at once, and writes the temperature at that time when the 5 minutes end

#### Scenario: Change below 0.1 degree
- **WHEN** the room temperature of VTherm changes by less than 0.1 °C since the last value written
- **THEN** the quirk writes nothing until the refresh

### Requirement: Failed write
When the service call to write the external sensor fails, the quirk SHALL log it and SHALL write again, without waiting for a change of 0.1 °C. It SHALL NOT raise the error to VTherm.

#### Scenario: The call fails
- **WHEN** `number.set_value` fails for the external sensor entity
- **THEN** the failure is logged, and the next change of the VTherm state after the 5 minutes since that write writes the current temperature, even under 0.1 °C (a change within the 5 minutes is written when they end), or the refresh does after 25 minutes

### Requirement: Unavailable valve
Home Assistant drops an unavailable entity silently in a service call. The quirk SHALL NOT write, and SHALL NOT count a value as written, while the external sensor entity of the valve has no state or is `unavailable`. The write SHALL be done at the next trigger, or when the entity is available again, whichever comes first, within the 5 minutes rule.

#### Scenario: Valve unavailable
- **WHEN** a write is due (startup, change or refresh) and the external sensor entity is unavailable
- **THEN** the quirk sends nothing and keeps the write due, and writes the current temperature at the next trigger

#### Scenario: Valve back
- **WHEN** the external sensor entity becomes available again while a write was skipped
- **THEN** the quirk writes the current temperature, and writes nothing when no write was skipped

### Requirement: Repair when the synchronization is enabled
The quirk SHALL raise a repair when the option to synchronize the device internal temperature is enabled in VTherm. The user SHALL disable that option: the quirk does not disable it, does not pause its own writes while it is on, and does not write the unscaled value itself. While the option is on, VTherm and the quirk write to the same entity and the behaviour of the valve is undefined.

#### Scenario: Synchronization enabled
- **WHEN** the VTherm of the valve has the synchronization of the device temperature enabled
- **THEN** a repair asks the user to disable it, and the quirk keeps writing its scaled value

### Requirement: No other writes
The quirk SHALL NOT write the valve position, the setpoint or the HVAC mode.

#### Scenario: Normal operation
- **WHEN** the quirk runs
- **THEN** its only service calls set the external sensor entity
