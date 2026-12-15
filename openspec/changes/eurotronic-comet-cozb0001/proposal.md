# Proposal

## Why

A user runs three Eurotronic Comet Zigbee (COZB0001) under Zigbee2MQTT (issue #12). The Comet uses the same Zigbee2MQTT converter as the Spirit SPZB0001: `valve_position` only works with `trv_mode` = 1, and every battery pull resets `trv_mode` to 2. The quirk `eurotronic_spzb0001` fixes this for the Spirit, but its page says the COZB0001 "is not detected". The quirk should cover both models.

## What Changes

- `eurotronic_spzb0001` also detects the Comet COZB0001 (Zigbee2MQTT, manufacturer Eurotronic). Behavior, scope and options stay the same as for the Spirit.
- The `quirk_id` stays `eurotronic_spzb0001`: renaming it would break existing config entries.
- The title of the quirk names both models (en, fr, de translations).
- The page `docs/quirks/eurotronic_spzb0001.md` covers both models, and says that Zigbee2MQTT reporting of `trv_mode` and `valve_position` must be configured for the quirk to see a reset after a battery pull.
- The three README files list both models.
- `CHANGELOG.md`: entry under `## [Unreleased]` / `### Added`.

## Capabilities

### New Capabilities
- `eurotronic-trv-mode`: detection of the Eurotronic Spirit and Comet under Zigbee2MQTT, and the `trv_mode` kept in line with the direct valve control of VTherm. No main spec exists yet for the Spirit; this change writes it for both models.

### Modified Capabilities

## Impact

- `custom_components/vtherm_quirks/quirks/eurotronic_spzb0001.py`: `match_device`, title, module docstring.
- `custom_components/vtherm_quirks/translations/{en,fr,de}.json`: title of the quirk (line 157).
- `tests/quirks/test_eurotronic_spzb0001.py`.
- `docs/quirks/eurotronic_spzb0001.md` (English only: the other quirk pages exist in English only), `README.md`, `README.fr.md`, `README.de.md`, `CONTRIBUTING.md` (no change expected), `CHANGELOG.md`.
- No new dependency, no change to config entries.

## Out of scope

- `over_valve` thermostats: VTherm fires no valve hook for `UnderlyingValve` (`send_percent_open` notifies nothing; only `UnderlyingValveRegulation` calls `async_after_valve_command`).
- Writing `trv_mode` on every valve command. Rejected: more Zigbee traffic and more battery wear.
- ZHA (no `trv_mode` or `valve_position` entity).
- Configuring the Zigbee2MQTT reporting from the quirk: the user does it in Zigbee2MQTT.
