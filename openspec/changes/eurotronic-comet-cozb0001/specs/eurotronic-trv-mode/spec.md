# Spec Delta

## Purpose

Keep the `trv_mode` of a Eurotronic Spirit or Comet Zigbee TRV, under Zigbee2MQTT, in line with the direct valve control of VTherm, so that the device follows `valve_position`.

## ADDED Requirements

### Requirement: Detection of the Spirit and the Comet
The quirk SHALL be offered for a Zigbee2MQTT device from manufacturer Eurotronic that is a Spirit Zigbee (SPZB0001) or a Comet Zigbee (COZB0001).

#### Scenario: Comet detected
- **WHEN** a Zigbee2MQTT device from Eurotronic is a COZB0001
- **THEN** the quirk is offered for it

#### Scenario: Spirit still detected
- **WHEN** a Zigbee2MQTT device from Eurotronic is a SPZB0001
- **THEN** the quirk is offered for it, as before

#### Scenario: Other devices
- **WHEN** the device is not from Eurotronic, not a SPZB0001 or COZB0001, or is not paired with Zigbee2MQTT (for example ZHA)
- **THEN** the quirk is not offered

### Requirement: Same behavior for both models
The quirk SHALL apply the same rules to the Comet and to the Spirit: `trv_mode` 1 with the direct valve control of VTherm on an `over_climate`, `trv_mode` 2 otherwise.

#### Scenario: Comet back in mode 2 after a battery pull
- **WHEN** the Comet reports `trv_mode` 2 while VTherm drives the valve directly
- **THEN** the quirk writes `trv_mode` 1 and writes the last opening of VTherm again on `valve_position`

#### Scenario: Reset not reported
- **WHEN** Zigbee2MQTT does not report `trv_mode` and the Comet restarts in mode 2
- **THEN** the quirk writes `trv_mode` 1 at the next Home Assistant startup, or when the thermostat leaves OFF

### Requirement: Same quirk id for both models
The quirk id SHALL stay `eurotronic_spzb0001`, and its title SHALL name both models.

#### Scenario: Existing configuration
- **WHEN** a config entry already uses `eurotronic_spzb0001`
- **THEN** it keeps working with no change

### Requirement: Reporting prerequisite documented
The documentation SHALL state that the Zigbee2MQTT reporting of `trv_mode` (and `valve_position`) must be configured for the quirk to see a reset by itself.

#### Scenario: Reader looks for the Comet
- **WHEN** a user reads the page of the quirk
- **THEN** the page lists the COZB0001 as supported and explains the reporting prerequisite and what happens without it
