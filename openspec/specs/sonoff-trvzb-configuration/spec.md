# sonoff-trvzb-configuration Specification

## Purpose

Tell users which VTherm settings matter for the Sonoff TRVZB quirk.

## Requirements

### Requirement: Repair when the device temperature synchronization is on
The `sonoff_trvzb` quirk SHALL report a repair issue `sync_device_internal_temp_unneeded` with severity WARNING while the VTherm has `sync_device_internal_temp` on. The issue SHALL disappear when it is off.

#### Scenario: Synchronization on
- **WHEN** the VTherm configuration has `sync_device_internal_temp` on
- **THEN** `check_configuration` includes `sync_device_internal_temp_unneeded` as a warning

#### Scenario: Synchronization off
- **WHEN** the VTherm configuration has `sync_device_internal_temp` off
- **THEN** `check_configuration` does not include `sync_device_internal_temp_unneeded`

### Requirement: The quirk never writes the temperature sensor select
The `sonoff_trvzb` quirk SHALL NOT write `temperature_sensor_select`.

#### Scenario: Valve command
- **WHEN** the quirk handles any valve command or repair
- **THEN** it writes only the opening and closing degrees and the other documented entities, never `temperature_sensor_select`

### Requirement: Documentation states the synchronization is unnecessary
The page `docs/quirks/sonoff_trvzb.md` SHALL say that the device temperature synchronization should be off, that the closing degree equals 100 minus the opening so the sensor select does not matter, and that the synchronization only adds Zigbee traffic. The translations of the repair SHALL say the same in en, fr and de.

#### Scenario: Reader checks the setting
- **WHEN** a user reads the settings of the VTherm in the page
- **THEN** the page tells them to turn the synchronization off and why
