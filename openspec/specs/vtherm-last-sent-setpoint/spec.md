# vtherm-last-sent-setpoint Specification

## Purpose

Give the quirks one public source for the setpoint VTherm last sent to an underlying climate.

## Requirements

### Requirement: Last sent setpoint from the runtime, then the legacy attribute
A quirk SHALL read the setpoint VTherm last sent to its underlying from `underlying_diagnostics` of the runtime. When that entry is missing, it SHALL read `underlying_temperature_tracking.underlyings.<entity_id>.last_sent_temperature` in the VTherm entity attribute `vtherm_over_climate`. When neither has an entry, the setpoint SHALL be unknown (`None`) and the quirk SHALL log one warning per thermostat and underlying.

#### Scenario: Setpoint sent by VTherm
- **WHEN** `underlying_diagnostics` holds an entry for the valve with `last_sent_temperature` 19.0
- **THEN** `moes_brt100` expects the valve to report 19.0 and writes it again after 30 s if it does not

#### Scenario: New setpoint seen
- **WHEN** the state of the VTherm entity changes and `last_sent_temperature` of the valve is different from the last one seen
- **THEN** `moes_brt100` starts the confirmation of the new setpoint

#### Scenario: Diagnostics win over the legacy attribute
- **WHEN** `underlying_diagnostics` holds an entry for the valve with `last_sent_temperature` 19.5 and the legacy attribute says 21.0
- **THEN** the setpoint of the valve is 19.5

#### Scenario: Core without the capability, legacy attribute
- **WHEN** the runtime has no `underlying_diagnostics` (or no entry for the valve) and the legacy attribute holds `last_sent_temperature` 21.0 for the valve
- **THEN** the setpoint of the valve is 21.0 and no warning is logged

#### Scenario: No source
- **WHEN** the runtime has no entry for the valve and the legacy attribute is missing or has no entry for the valve
- **THEN** the setpoint is unknown, `moes_brt100` confirms the setpoint of VTherm never, still confirms its own off setpoint, and never uses the target of VTherm
- **AND** one warning is logged, and not another one on the next state changes of VTherm

#### Scenario: Bad value
- **WHEN** the entry of the valve has `last_sent_temperature` `None` or a string that is not a number
- **THEN** the setpoint is unknown, a numeric string is converted, no warning is logged, and the next source is not read

#### Scenario: Entry of another underlying
- **WHEN** `underlying_diagnostics` holds only entries for other entities and the legacy attribute has none for the valve
- **THEN** the setpoint of the valve is unknown

#### Scenario: Tuya TV02 with the capability
- **WHEN** `underlying_diagnostics` holds an entry for the valve with `last_sent_temperature` 19.5
- **THEN** `tuya_tv02` writes 19.5 again after a schedule change, and not the target of VTherm

#### Scenario: Tuya TV02 without the setpoint
- **WHEN** the setpoint of the valve is unknown
- **THEN** `tuya_tv02` falls back to the regulated target temperature, then the target temperature, as before
