# Changelog
All notable changes of Versatile Thermostat Quirks. The format follows [Keep a Changelog](https://keepachangelog.com/) and the
versions follow [Semantic Versioning](https://semver.org/). Versions before 0.1.1 used PEP 440 pre-release names.

## [Unreleased]

### Added
- Aqara Radiator Thermostat W600 over Matter. The quirk `aqara_w600` reduces the writes of the temperature offset when Versatile Thermostat synchronizes the device temperature in calibration mode: it keeps the current offset while the reading, which moves in steps of 0.5 °C, is within 0.25 °C of the room, and while the last correction is not visible in the reading yet (16 minutes at most), so the offset does not run away. It raises a repair when the calibration is off in the thermostat, and one for a firmware older than 1.1.1.2. Not field-tested yet, see `docs/quirks/aqara_w600.md`.

## [0.4.0]
The stable release of the 0.4.0 betas: a UI plugin for `vtherm_dashboard` 0.4 and a `Dashboard integration` service, new quirks for the Danfoss Ally and the Moes BRT-100-TRV, support of the Eurotronic Comet Zigbee, fixes for the Tuya TV02 and the Sonoff TRVZB, and the category of the manifest for HACS.

### Added
- The quirk `eurotronic_spzb0001` also detects the Eurotronic Comet Zigbee (COZB0001) under Zigbee2MQTT. The quirk id does not change.
- `eurotronic_spzb0001` supports `over_valve` thermostats whose underlying is the `valve_position` of a Spirit or a Comet: it keeps
  `trv_mode` on 1 and writes the current opening again after a reset.
- `eurotronic_spzb0001`, `over_climate` with direct valve control: about 5 seconds after a `heat` command of Versatile Thermostat, the
  quirk writes `trv_mode` 1 again, because a Comet leaves mode 1 on `heat` and `off`. These writes have their own limit, and the quirk
  stops when the thermostat keeps sending the same mode while the TRV shows `auto`.
- Repair issue `comet_loop_settings`: a Spirit or a Comet on `over_climate` with "Repair incorrect state" or "Follow underlying changes" / Follow
  Device Changes on.
- For the quirk to see a reset of `trv_mode` after a battery pull, the reporting of `trv_mode` and `valve_position` must be configured
  in Zigbee2MQTT; a reset is seen at the next report. See `docs/quirks/eurotronic_trv.md`.
- A section `Quirks` in the configuration of a thermostat in `vtherm_dashboard` 0.4.0 or later: list, add, edit and delete the quirks of the underlyings, with the state and the alerts of each quirk. The form is drawn from the options of the quirk. See `docs/quirks/dashboard.md`.
- Moes BRT-100-TRV (Zigbee2MQTT), see issue #14. The quirk keeps the preset `manual`, sends a low setpoint (option `off_setpoint`, 5 °C by default) when Versatile Thermostat turns off or goes to sleep, since the valve has no `off`, and sends again a setpoint that the valve does not report within 30 seconds (3 times at most, then a repair issue). It never writes the position or the state of the valve. It reads the setpoint last sent in `underlying_diagnostics` of the thermostat (`vtherm_api` 0.14.1 or later), which Versatile Thermostat 12.1.1 publishes instead of the attribute `underlying_temperature_tracking`; without it, it still reads the old attribute, which older cores publish. If neither has it, the setpoint is unknown and a warning is logged once.
- Danfoss Ally (Zigbee2MQTT), see issue #25. The quirk `danfoss_ally` writes the room temperature of VTherm to the external sensor of the valve in hundredths of a degree (21.0 °C gives `2100`), refreshes it every 25 minutes, on a change of 0.1 °C (5 minutes apart at least) and when the valve resets it to `-8000`. The 5 minutes is the figure Danfoss gives for Room Sensor Mode; the quirk does not read `radiator_covered`, so with an exposed radiator (Auto Offset Mode, where Danfoss advises 30 minutes) it costs some battery. It writes nothing when the temperature is unknown or when the valve is unavailable, never writes `-8000`, and raises a repair when "synchronize device internal temperature" is on: you must turn that option off, the quirk does not pause its writes while it is on. It never writes the position, the setpoint or the HVAC mode. Not tested on a real valve, see `docs/quirks/danfoss_ally.md`.
- The manifest lists the category `climate.thermostats_heating`, see issue #35. This removes the warning "The integration manifest has no categories" of the `hacs` job of the CI.

### Changed
- `eurotronic_spzb0001`, `over_climate`: the quirk writes no `trv_mode` while the thermostat is off or its state is not known yet,
  for the Spirit as for the Comet.
- `eurotronic_spzb0001`, `over_climate` with direct valve control: when the thermostat leaves OFF, `trv_mode` is written at the first
  valve command, after the hvac_mode, and no longer from the hook before it, whose order against `heat` was not guaranteed.
- The first configuration flow creates the `Dashboard integration` service, and the next ones create the quirk entries. An installation that already has quirk entries gets a repair that creates the service.
- Requires `vtherm_api` 0.13.1 or later and Home Assistant 2026.9 or later.

### Fixed
- Tuya TV02: under Zigbee2MQTT the quirk took the valve for a ZHA one, because Home Assistant adds the preset `none`, and kept setting
  `none` instead of `manual` until the repair `preset_keeps_changing` (#15).
- Tuya TV02: the repair `follow_underlying_enabled` also sees the switch of the Follow Device Changes plugin, which replaces
  "Follow underlying temperature changes" in recent Versatile Thermostat cores. The setting of older cores is still read.
- Tuya TV02, see issue #14: with Versatile Thermostat 12.1.1 the quirk `tuya_tv02` reads the setpoint last sent in `underlying_diagnostics` of the thermostat (`vtherm_api` 0.14.1 or later), since the attribute `underlying_temperature_tracking` is no longer published. Without it, it still reads the old attribute, which older cores publish. If neither has it, the setpoint is unknown and a warning is logged once.
- Sonoff TRVZB, see issue #21: the docs called the device temperature synchronization "compatible" and asked users to set `temperature_sensor_select` themselves. The quirk writes the closing degree as 100 - opening, so the select does not change the valve position and the synchronization only adds Zigbee traffic. The docs now say to turn it off, and the quirk reports a warning repair `sync_device_internal_temp_unneeded` while it is on. The quirk never writes `temperature_sensor_select`.

### For contributors
- The module, the test and the documentation page of the Eurotronic quirk are named `eurotronic_trv`
  (`docs/quirks/eurotronic_trv.md`). The quirk id stays `eurotronic_spzb0001`, which the config entries store.
- The release skill is in `.agents/skills/release/`; `.claude/skills/release/` points to it. For a stable version, the changelog
  takes over the sections of its pre-releases.
- `worktrees/` and `.worktrees/` are ignored by Git.
- The UI module is in `ui/` (Node 24, `npm ci`, `npm run build`). It is not committed: the CI jobs `ui` and `package` build it, the release archive carries it, and `scripts/check_release_archive.py` checks the archive.
- Websocket commands `vtherm_quirks/...` (administrators only) to list, read, create, update and delete the quirks of a thermostat, and to read the option descriptors and the status. See `CONTRIBUTING.md`.
- The `hacs` job of the CI no longer ignores the check `brands`.
- The CI installs the `bluetooth` extra of `pytest-homeassistant` (`requirements_test.txt`): `habluetooth` 10 removed `recover_adapter`, which the plugin patches in every test.

## [0.4.0-beta3]
A quirk for the Danfoss Ally valve, a fix for the Moes BRT-100-TRV and the Tuya TV02 with Versatile Thermostat 12.1.1, and a warning for the Sonoff TRVZB device temperature synchronization.

### Added
- Danfoss Ally (Zigbee2MQTT), see issue #25. The quirk `danfoss_ally` writes the room temperature of VTherm to the external sensor of the valve in hundredths of a degree (21.0 °C gives `2100`), refreshes it every 25 minutes, on a change of 0.1 °C (5 minutes apart at least) and when the valve resets it to `-8000`. The 5 minutes is the figure Danfoss gives for Room Sensor Mode; the quirk does not read `radiator_covered`, so with an exposed radiator (Auto Offset Mode, where Danfoss advises 30 minutes) it costs some battery. It writes nothing when the temperature is unknown or when the valve is unavailable, never writes `-8000`, and raises a repair when "synchronize device internal temperature" is on: you must turn that option off, the quirk does not pause its writes while it is on. It never writes the position, the setpoint or the HVAC mode. Not tested on a real valve, see `docs/quirks/danfoss_ally.md`.

### Fixed
- Sonoff TRVZB, see issue #21: the docs called the device temperature synchronization "compatible" and asked users to set `temperature_sensor_select` themselves. The quirk writes the closing degree as 100 - opening, so the select does not change the valve position and the synchronization only adds Zigbee traffic. The docs now say to turn it off, and the quirk reports a warning repair `sync_device_internal_temp_unneeded` while it is on. The quirk never writes `temperature_sensor_select`.
- Moes BRT-100-TRV, see issue #14: the quirk confirmed no setpoint with Versatile Thermostat 12.1.1, which no longer publishes the attribute `underlying_temperature_tracking`. The quirks `moes_brt100` and `tuya_tv02` now read the setpoint last sent in `underlying_diagnostics` of the thermostat (`vtherm_api` 0.14.1 or later). Without it they still read the old attribute, which older cores publish. If neither has it, the setpoint is unknown and a warning is logged once.

### For contributors
- The CI installs the `bluetooth` extra of `pytest-homeassistant` (`requirements_test.txt`): `habluetooth` 10 removed `recover_adapter`, which the plugin patches in every test.

## [0.4.0-beta2]
The first beta with a UI plugin for `vtherm_dashboard` 0.4, a `Dashboard integration` service, and a quirk for the Moes BRT-100-TRV.

### Added
- A section `Quirks` in the configuration of a thermostat in `vtherm_dashboard` 0.4.0 or later: list, add, edit and delete the quirks of the underlyings, with the state and the alerts of each quirk. The form is drawn from the options of the quirk. See `docs/quirks/dashboard.md`.
- Moes BRT-100-TRV (Zigbee2MQTT), see issue #14. The quirk keeps the preset `manual`, sends a low setpoint (option `off_setpoint`, 5 °C by default) when Versatile Thermostat turns off or goes to sleep, since the valve has no `off`, and sends again a setpoint that the valve does not report within 30 seconds (3 times at most, then a repair issue). It never writes the position or the state of the valve.

### Changed
- The first configuration flow creates the `Dashboard integration` service, and the next ones create the quirk entries. An installation that already has quirk entries gets a repair that creates the service.
- Requires `vtherm_api` 0.13.1 or later and Home Assistant 2026.9 or later.

### For contributors
- The UI module is in `ui/` (Node 24, `npm ci`, `npm run build`). It is not committed: the CI jobs `ui` and `package` build it, the release archive carries it, and `scripts/check_release_archive.py` checks the archive.
- Websocket commands `vtherm_quirks/...` (administrators only) to list, read, create, update and delete the quirks of a thermostat, and to read the option descriptors and the status. See `CONTRIBUTING.md`.
- The `hacs` job of the CI no longer ignores the check `brands`.

## [0.4.0-beta1]
The Eurotronic quirk supports the Comet Zigbee (COZB0001), and the Tuya TV02 quirk works again under Zigbee2MQTT.

### Added
- The quirk `eurotronic_spzb0001` also detects the Eurotronic Comet Zigbee (COZB0001) under Zigbee2MQTT. The quirk id does not change.
- `eurotronic_spzb0001` supports `over_valve` thermostats whose underlying is the `valve_position` of a Spirit or a Comet: it keeps
  `trv_mode` on 1 and writes the current opening again after a reset.
- `eurotronic_spzb0001`, `over_climate` with direct valve control: about 5 seconds after a `heat` command of Versatile Thermostat, the
  quirk writes `trv_mode` 1 again, because a Comet leaves mode 1 on `heat` and `off`. These writes have their own limit, and the quirk
  stops when the thermostat keeps sending the same mode while the TRV shows `auto`.
- Repair issue `comet_loop_settings`: a Spirit or a Comet on `over_climate` with "Repair incorrect state" or "Follow underlying changes" / Follow
  Device Changes on.
- For the quirk to see a reset of `trv_mode` after a battery pull, the reporting of `trv_mode` and `valve_position` must be configured
  in Zigbee2MQTT; a reset is seen at the next report. See `docs/quirks/eurotronic_trv.md`.

### Changed
- `eurotronic_spzb0001`, `over_climate`: the quirk writes no `trv_mode` while the thermostat is off or its state is not known yet,
  for the Spirit as for the Comet.
- `eurotronic_spzb0001`, `over_climate` with direct valve control: when the thermostat leaves OFF, `trv_mode` is written at the first
  valve command, after the hvac_mode, and no longer from the hook before it, whose order against `heat` was not guaranteed.

### Fixed
- Tuya TV02: under Zigbee2MQTT the quirk took the valve for a ZHA one, because Home Assistant adds the preset `none`, and kept setting
  `none` instead of `manual` until the repair `preset_keeps_changing` (#15).
- Tuya TV02: the repair `follow_underlying_enabled` also sees the switch of the Follow Device Changes plugin, which replaces
  "Follow underlying temperature changes" in recent Versatile Thermostat cores. The setting of older cores is still read.
### For contributors
- The module, the test and the documentation page of the Eurotronic quirk are named `eurotronic_trv`
  (`docs/quirks/eurotronic_trv.md`). The quirk id stays `eurotronic_spzb0001`, which the config entries store.
- The release skill is in `.agents/skills/release/`; `.claude/skills/release/` points to it. For a stable version, the changelog
  takes over the sections of its pre-releases.
- `worktrees/` and `.worktrees/` are ignored by Git.

## [0.3.0]
The stable release of 0.3.0-beta1, with a new release process. Nothing changes in the integration since 0.3.0-beta1.

### Added
- `CHANGELOG.md`, with a section for every version since 0.1.0.alpha1. The GitHub Releases start with the section of their version.

### For contributors
- The release workflow no longer changes `manifest.json` or moves the tag: a release commit sets the version and writes the section of
  this changelog, the tag must match the manifest, the CI runs again on the tag, and the Release is published with the section of the
  changelog and the notes generated by GitHub. See the "Releasing" section of `CONTRIBUTING.md`.
- The CI also runs on the branches `release/**`, and its jobs are `hacs`, `hassfest` and `python`.
- A release tag is a semantic version (`v0.3.0`, `v0.3.1-beta1`): PEP 440 forms such as `v0.4.0.alpha1` are refused. The Release is
  published directly, marked as pre-release when the tag has a suffix.

## [0.3.0-beta1]
The quirks take over the valve writes of Versatile Thermostat, for the slam close of the Sonoff TRVZB.

### Added
- The quirks receive the before-write calls of Versatile Thermostat (valve write and calibration offset).
- Sonoff TRVZB: slam close. Before Versatile Thermostat closes an open valve, the quirk pre-opens it (10 % by default), then closes
  it firmly, so that the motor keeps its calibration.
- Sonoff TRVZB: the valve recalibration drives the TRV through heating and idle, and the closing degree follows each forced opening.

### Changed
- Requires `vtherm_api` 0.10.0 or later, so a Versatile Thermostat release that calls the underlying hooks.

### Fixed
- Sonoff TRV-ZBT: the slam close before OFF runs once, and the temperature source is always restored, even with slow writes.

## [0.2.0]
The stable release of 0.2.0-beta1, without other change.

## [0.2.0-beta1]
A new quirk for Honeywell Evohome zones.

### Added
- Honeywell Evohome (through RAMSES CC): the quirk keeps the regulated temperature sent to the zone at or above a minimum (6 °C by
  default), so that the zone does not switch between `off` and `heat` at the 5 °C frost protection (issue #6).

## [0.1.1]
The stable release of 0.1.1-beta2, without other change.

## [0.1.1-beta2]
A fix for the Sonoff TRVZB.

### Fixed
- Sonoff TRVZB: two instances of the quirk no longer fight over the closing value of the same valve after a reload.

## [0.1.1-beta1]
A fix for the start of Home Assistant.

### Fixed
- The reload of the VTherms that miss a quirk waits for Versatile Thermostat to finish starting.

### For contributors
- `.pylintrc` with 180 columns, as Versatile Thermostat.

## [0.1.0]
The first stable release.

### For contributors
- The tests run with `pytest-homeassistant`.

## [0.1.0.alpha2]
Three new quirks.

### Added
- Quirks for the Sonoff TRVZB, the Tuya TV02 and the Eurotronic SPZB0001.

### Removed
- The unused `strings.json`.

### For contributors
- The quirks share the entity roles, the Tuya preset logic and the common plumbing of `BaseQuirk`.
- The tests follow `vtherm_api` 0.9.0 and Home Assistant 2026.10.

## [0.1.0.alpha1]
The first version: a framework of quirks for Versatile Thermostat, and two quirks.

### Added
- A framework of quirks: registry with automatic discovery, manager, config flow, and Home Assistant repairs that report what prevents
  a quirk from working.
- Sonoff TRV-ZBT: replaces the valve kick blueprint.
- Moes TRV801 / Tuya TRV601.
- Brand icon and logo; README in English, French and German.

### For contributors
- CI (HACS, hassfest, tests) and a release workflow that builds the HACS archive from a version tag.
