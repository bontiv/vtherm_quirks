# Spec Delta

## Purpose
Give the quirks one public source for the setpoint VTherm last sent to an underlying climate.

## ADDED Requirements

### Requirement: Last sent setpoint from the runtime
A quirk SHALL read the setpoint VTherm last sent to its underlying from `underlying_diagnostics` of the runtime, in the entry whose `entity_id` is the underlying of the quirk, field `last_sent_temperature`. It SHALL NOT read the attribute `underlying_temperature_tracking` of the VTherm entity. When the runtime has no `underlying_diagnostics`, has no entry for the underlying, or the field is `None`, the quirk SHALL treat the setpoint as unknown.

#### Scenario: Setpoint sent by VTherm
- **WHEN** `underlying_diagnostics` holds an entry for the valve with `last_sent_temperature` 19.0
- **THEN** `moes_brt100` expects the valve to report 19.0 and writes it again after 30 s if it does not

#### Scenario: New setpoint seen
- **WHEN** the state of the VTherm entity changes and `last_sent_temperature` of the valve is different from the last one seen
- **THEN** `moes_brt100` starts the confirmation of the new setpoint

#### Scenario: Core without the capability
- **WHEN** the runtime has no `underlying_diagnostics`
- **THEN** `moes_brt100` confirms the setpoint of VTherm never, still confirms its own off setpoint, and never uses the target of VTherm

#### Scenario: Entry of another underlying
- **WHEN** `underlying_diagnostics` holds only entries for other entities
- **THEN** the setpoint of the valve is unknown

#### Scenario: Tuya TV02 with the capability
- **WHEN** `underlying_diagnostics` holds an entry for the valve with `last_sent_temperature` 19.5
- **THEN** `tuya_tv02` writes 19.5 again after a schedule change, and not the target of VTherm

#### Scenario: Tuya TV02 without the setpoint
- **WHEN** the setpoint of the valve is unknown
- **THEN** `tuya_tv02` falls back to the regulated target temperature, then the target temperature, as before
