# Spec Delta

## Purpose

Keep the `trv_mode` of a Eurotronic Spirit or Comet Zigbee TRV, under Zigbee2MQTT, in line with the valve control of VTherm, so that the device follows `valve_position`.

## ADDED Requirements

### Requirement: Detection of the Spirit and the Comet
The quirk SHALL be offered for a Zigbee2MQTT device from manufacturer Eurotronic that is a Spirit Zigbee (SPZB0001) or a Comet Zigbee (COZB0001).

#### Scenario: Comet detected
- **WHEN** a Zigbee2MQTT device from Eurotronic has the model or model id COZB0001
- **THEN** the quirk is offered for it

#### Scenario: Spirit still detected
- **WHEN** a Zigbee2MQTT device from Eurotronic is a SPZB0001
- **THEN** the quirk is offered for it, as before

#### Scenario: Other devices
- **WHEN** the device is not from Eurotronic, not a SPZB0001 or COZB0001, or is not paired with Zigbee2MQTT (for example ZHA)
- **THEN** the quirk is not offered

### Requirement: Same quirk id for both models
The quirk id SHALL stay `eurotronic_spzb0001`, and its title SHALL name both models.

#### Scenario: Existing configuration
- **WHEN** a config entry already uses `eurotronic_spzb0001`
- **THEN** it keeps working with no change

### Requirement: Mode kept on 1 with direct valve control
For an `over_climate` thermostat with direct valve control, the quirk SHALL keep `trv_mode` on 1, and on 2 otherwise.

#### Scenario: Back in mode 2 after a battery pull
- **WHEN** the device reports `trv_mode` 2 while VTherm drives the valve directly
- **THEN** the quirk writes `trv_mode` 1 and writes the last opening of VTherm again on `valve_position`

#### Scenario: Reset not reported
- **WHEN** Zigbee2MQTT does not report `trv_mode` and the device restarts in mode 2
- **THEN** the quirk writes `trv_mode` 1 at the next Home Assistant startup, or when the thermostat leaves OFF

### Requirement: Over_valve thermostats
The quirk SHALL be offered for an `over_valve` thermostat whose underlying is the `valve_position` entity of a Spirit or a Comet, and SHALL keep `trv_mode` on 1 for it.

#### Scenario: Startup with the device in mode 2
- **WHEN** Home Assistant starts and the `trv_mode` of the device is 2
- **THEN** the quirk writes `trv_mode` 1 and writes the current state of `valve_position` again

#### Scenario: Reset reported by Zigbee2MQTT
- **WHEN** the `trv_mode` entity changes to 2 while the thermostat runs
- **THEN** the quirk writes `trv_mode` 1, without any command from VTherm

#### Scenario: No mode written for an off thermostat
- **WHEN** the thermostat is `off` and `trv_mode` is already 1
- **THEN** the quirk writes nothing

### Requirement: Limit of corrections
The quirk SHALL stop writing `trv_mode` after 3 corrections in one hour and SHALL raise a repair issue. A correction is a write the quirk makes by itself, after a reported `trv_mode` that is not the wanted one or after a valve command. A write after a hvac_mode command of VTherm is not a correction.

#### Scenario: Device keeps leaving mode 1
- **WHEN** `trv_mode` goes back to 2 a fourth time within an hour, outside the window that follows a hvac_mode command
- **THEN** the quirk writes nothing more and raises the repair issue `trv_mode_keeps_changing`

#### Scenario: Write after a command is not counted
- **WHEN** the quirk writes `trv_mode` 1 after a hvac_mode command of VTherm
- **THEN** the count of corrections of the hour does not change

#### Scenario: Reports inside the window are not counted
- **WHEN** a `trv_mode` 2 is reported within 30 seconds after a hvac_mode command of VTherm
- **THEN** it is not counted as a correction and the quirk does not write at once

#### Scenario: Reports after the window are counted
- **WHEN** a `trv_mode` 2 is reported more than 30 seconds after the last hvac_mode command
- **THEN** the quirk corrects it and counts it, with the usual limit of 3 per hour

### Requirement: Mode written again after a heat command
For an `over_climate` thermostat with direct valve control, the quirk SHALL write `trv_mode` 1 and the last opening again about 5 seconds after a hvac_mode command that VTherm sends to the device, except for `off` and for a command that carries a cause. A Comet sets `trv_mode` to 2 on `heat`.

#### Scenario: Comet after heat
- **WHEN** VTherm sends `heat` to a Comet, with no command cause, and the device sets `trv_mode` to 2
- **THEN** about 5 seconds after the command the quirk writes `trv_mode` 1, writes the last opening again, and counts no correction

#### Scenario: Reporting not configured
- **WHEN** Zigbee2MQTT does not report `trv_mode`, so Home Assistant still shows 1
- **THEN** the quirk writes `trv_mode` 1 after the command anyway

#### Scenario: Commands in a row
- **WHEN** VTherm sends two hvac_mode commands within the delay
- **THEN** the quirk makes one write, after the second command

#### Scenario: Not for other modes
- **WHEN** the wanted mode is 2 (no direct valve control), or the thermostat is `over_valve`
- **THEN** the quirk makes no write after a hvac_mode command

### Requirement: No write while VTherm is off
For an `over_climate` thermostat, with a Spirit and with a Comet alike, the quirk SHALL NOT write `trv_mode` while the thermostat is `off` or its state is not known yet, whatever the trigger (hvac_mode command `off`, startup, valve command, reported `trv_mode`), so that a Comet stays `off` and does not go to `auto`. An `over_valve` thermostat is not concerned: VTherm sends no hvac_mode to the device and no hook when it leaves OFF.

#### Scenario: VTherm turned off
- **WHEN** VTherm sends `off` to a Comet or a Spirit with direct valve control
- **THEN** the quirk starts no write, and the Comet stays `off` with `trv_mode` 2

#### Scenario: Report of trv_mode while off
- **WHEN** the device reports `trv_mode` 2 while the thermostat is `off`
- **THEN** the quirk does not correct it

#### Scenario: Startup with the thermostat off
- **WHEN** Home Assistant starts, the thermostat is `off` and the device is in `trv_mode` 2
- **THEN** the quirk writes nothing until the thermostat leaves OFF

#### Scenario: Valve command while off
- **WHEN** VTherm sends a valve command to close the valve while it is `off`
- **THEN** the quirk writes no `trv_mode`

#### Scenario: Thermostat state not known yet
- **WHEN** Home Assistant starts and the state of the thermostat is not restored yet
- **THEN** the quirk writes nothing and waits for the next trigger

#### Scenario: Over_valve thermostat off
- **WHEN** an `over_valve` thermostat is `off` and the device reports `trv_mode` 2
- **THEN** the quirk writes `trv_mode` 1, as when the thermostat runs

#### Scenario: Leaving OFF
- **WHEN** VTherm is about to send `heat` after `off`
- **THEN** the quirk writes nothing before the command, and writes `trv_mode` 1 and the opening at the first valve command that VTherm sends after it, for a Spirit and for a Comet

#### Scenario: Order at the device when leaving OFF
- **WHEN** a Comet with direct valve control is `off` and VTherm sends `heat`
- **THEN** the device receives `heat` first and `trv_mode` 1 after it, and ends in `auto` with `trv_mode` 1, with one write of `trv_mode`

#### Scenario: Off again before a valve command
- **WHEN** VTherm leaves OFF and goes back to `off` before any valve command with another mode
- **THEN** the quirk writes nothing

#### Scenario: Leaving OFF without direct valve control
- **WHEN** the wanted mode is 2 and VTherm leaves OFF
- **THEN** the quirk writes `trv_mode` 2 when VTherm is about to send the command, since no valve command follows

#### Scenario: Documentation of the rule
- **WHEN** a user reads the page of the quirk about the `off` state
- **THEN** the page states that the quirk writes nothing while VTherm is `off` and writes the mode when VTherm leaves OFF, and does not state what the valve does in `trv_mode` 2 while `off`, which was not measured

### Requirement: Commands that carry a cause are ignored
The quirk SHALL start no write and count nothing for a hvac_mode command whose command cause is set, such as a command of the plugin Follow Device Changes or of the VTherm tracking of device changes.

#### Scenario: Plugin adopts auto
- **WHEN** the Comet reports `auto` and the plugin Follow Device Changes makes VTherm send `auto` with its own cause
- **THEN** the quirk makes no write after that command and counts no signature

#### Scenario: Command of the user
- **WHEN** a user or the repair manager of VTherm sends `heat` with no cause
- **THEN** the quirk applies the requirement "Mode written again after a heat command"

### Requirement: Loop signature
The quirk SHALL count a hvac_mode command that repeats the last hvac_mode sent to the device while the device shows `auto`, and after 3 of them in 6 hours, whatever the rate, SHALL stop writing `trv_mode` and raise the repair issue `trv_mode_keeps_changing`, until the thermostat leaves OFF.

#### Scenario: Repair loop with a slow cycle
- **WHEN** `repair_incorrect_state` makes VTherm send `heat` every 10 minutes while the Comet shows `auto`
- **THEN** the quirk stops at the third repeat (the fourth `heat`), even though it made fewer than 10 writes in an hour

#### Scenario: Alternation heat and off
- **WHEN** VTherm sends `heat`, `off`, `heat`, `off` (for example window detection) and the Comet shows `auto` before each command
- **THEN** no command repeats the last mode, nothing counts, and the quirk keeps working

#### Scenario: Single command
- **WHEN** one `heat` command arrives while the Comet shows `auto`, after an `off`
- **THEN** it does not count

#### Scenario: Signatures expire
- **WHEN** 6 hours pass after a repeat
- **THEN** it no longer counts

#### Scenario: Command with a cause
- **WHEN** a repeated command carries a command cause
- **THEN** it does not count (see "Commands that carry a cause are ignored")

### Requirement: Budget of writes after commands
The quirk SHALL make at least 60 seconds between two writes made after hvac_mode commands, and at most 10 per hour, comparing the gap strictly. Over the budget it SHALL stop writing, raise the repair issue `trv_mode_keeps_changing`, and send no hvac_mode to the device.

#### Scenario: Gap of exactly 60 seconds
- **WHEN** two commands lead to writes exactly 60 seconds apart
- **THEN** the second write is made and the quirk does not stop

#### Scenario: Gap shorter than 60 seconds
- **WHEN** a second write is due less than 60 seconds after the previous one
- **THEN** the quirk does not make it and stops with the repair issue

#### Scenario: Quirk never changes the hvac_mode
- **WHEN** the quirk writes `trv_mode` or `valve_position`
- **THEN** it sends no `climate` service call

### Requirement: Configuration warning for the Comet on over_climate
The quirk SHALL report a configuration issue when a Comet is used with `over_climate` and direct valve control and `repair_incorrect_state` is on, or the Follow Device Changes switch is on.

#### Scenario: Repair option on
- **WHEN** the Comet is the underlying of an `over_climate` thermostat with direct valve control and `repair_incorrect_state` is on
- **THEN** the quirk reports the issue, which names the setting to turn off

#### Scenario: Follow Device Changes on
- **WHEN** the same thermostat has the Follow Device Changes switch on
- **THEN** the quirk reports the issue

#### Scenario: Settings off or other setups
- **WHEN** both settings are off, or the thermostat is `over_valve`, or the device is a Spirit
- **THEN** the quirk reports no such issue

### Requirement: Reporting prerequisite documented
The documentation SHALL state that the Zigbee2MQTT reporting of `trv_mode` (and `valve_position`) must be configured for the quirk to see a reset by itself, and that the reset can take up to the maximum reporting interval to be seen.

#### Scenario: Reader looks for the Comet
- **WHEN** a user reads the page of the quirk
- **THEN** the page lists the COZB0001 as supported, the supported thermostat types, the reporting prerequisite and what happens without it

#### Scenario: Reporting not configured
- **WHEN** the reader has not configured the reporting
- **THEN** the page says the mode is written again only at Home Assistant startup, and for `over_climate` when the thermostat leaves OFF or after a `heat` command

### Requirement: Coupling of the Comet documented
The documentation SHALL describe the coupling observed on the Comet between `system_mode` and `trv_mode`, and SHALL tell the user to keep `repair_incorrect_state` and "follow underlying changes" (Follow Device Changes) off for a Comet on `over_climate` with direct valve control.

#### Scenario: Reader uses over_climate
- **WHEN** a user reads the page before using a Comet with `over_climate`
- **THEN** the page says that `heat` and `off` set `trv_mode` to 2, that `trv_mode` 1 sets `system_mode` to `auto`, that the quirk writes `trv_mode` again after `heat` only, that the observation comes from one device, and which two settings to keep off
