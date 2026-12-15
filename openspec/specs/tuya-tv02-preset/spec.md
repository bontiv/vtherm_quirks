# tuya-tv02-preset Specification

## Purpose
Keep a Tuya TV02 valve (and its white labels) in its manual preset while VTherm heats, using the preset names of the integration,
Zigbee2MQTT or ZHA, that exposes the valve.

## Requirements

### Requirement: Zigbee2MQTT valve recognised by its presets
The quirk SHALL treat the valve as a Zigbee2MQTT valve when its preset list holds `manual` or `auto`, whatever other presets the list
holds, including `none`.

#### Scenario: Zigbee2MQTT presets as shown by Home Assistant
- **WHEN** VTherm heats and the valve shows the presets `none`, `auto`, `manual`, `holiday` with the preset `manual`
- **THEN** the quirk sends no preset and raises no repair

#### Scenario: Zigbee2MQTT valve back on its schedule
- **WHEN** VTherm heats and the valve, with the presets `none`, `auto`, `manual`, `holiday`, goes to the preset `auto`
- **THEN** the quirk sends the preset `manual`

#### Scenario: Zigbee2MQTT schedule kept
- **WHEN** the option `keep_schedule` is on, VTherm heats and the valve, with the presets `none`, `auto`, `manual`, `holiday`, is in
  the preset `auto`
- **THEN** the quirk sends no preset

### Requirement: ZHA valve recognised by its presets
The quirk SHALL treat the valve as a ZHA valve when its preset list holds neither `manual` nor `auto` but holds `none` or `schedule`,
and SHALL then enforce the preset `none` while VTherm heats.

#### Scenario: ZHA valve on its schedule
- **WHEN** VTherm heats and the valve, with the presets `none`, `schedule`, `holiday`, `frost protect`, is in the preset `schedule`
- **THEN** the quirk sends the preset `none`

#### Scenario: ZHA valve in manual
- **WHEN** VTherm heats and the valve, with the presets `none`, `schedule`, `holiday`, `frost protect`, is in the preset `none`
- **THEN** the quirk sends no preset
