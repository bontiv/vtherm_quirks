# Proposal

## Why

A user runs three Eurotronic Comet Zigbee (COZB0001) under Zigbee2MQTT (issue #12). The Comet uses the same Zigbee2MQTT converter as the Spirit SPZB0001: `valve_position` only works with `trv_mode` = 1, and every battery pull resets `trv_mode` to 2. The quirk `eurotronic_spzb0001` fixes this for the Spirit, but only for `over_climate` with direct valve control, and its page says the COZB0001 "is not detected".

The reporter then gave facts that change the scope (comment of 2026-12-12):
- The three Comets are `over_valve` thermostats (underlying `number.*_valve_position`, SmartPI), not `over_climate`. The quirk as first planned would not be offered for them.
- On a Comet (firmware `00560210`) the `system_mode` is coupled to `trv_mode` in the device: `system_mode: off` and `system_mode: heat` both set `trv_mode` to 2, and `trv_mode: 1` sets `system_mode` to `auto`. With `over_climate` and direct valve control, every off/heat command of VTherm takes the valve out of direct control, and the quirk gives up after 3 corrections.
- The reset after a battery pull reaches Home Assistant only through the Zigbee2MQTT reporting (up to about 10 minutes), and a reported state can stay stale for minutes.

## What Changes

- `eurotronic_spzb0001` detects the Comet COZB0001 (Zigbee2MQTT, manufacturer Eurotronic) as well as the Spirit. Done in commit b5af48a (detection, title, docs, tests, changelog).
- The quirk also handles `over_valve` thermostats whose underlying is the `valve_position` number of the device: it keeps `trv_mode` on 1 (startup, change of the select, reset reported by Zigbee2MQTT), with no hook of VTherm. It applies to the Spirit and the Comet.
- On `over_climate` with direct valve control, the Comet stays supported and the coupling between `system_mode` and `trv_mode` is handled (option B, chosen by the maintainer): after a `heat` command of VTherm the quirk waits a short delay, writes `trv_mode` 1 again, and does not count that in its limit of 3 corrections per hour. No hook is added to the quirk manager.
- A loop analysis (Python models, one device, not Home Assistant) showed two loops between VTherm, the Comet and the quirk: with the VTherm option `repair_incorrect_state` on, and with the plugin Follow Device Changes on. Six fixes join option B: no write after a command that carries a cause (plugin commands), no write after `off`, a loop signature (3 commands received while the device is `auto`, in 6 hours, then stop with the repair issue), a configuration warning when either setting is on, a strict 60 s gap, and documentation that keeps both settings off. A `heat` sent from outside every 10 minutes stays a known residual risk.
- The `quirk_id` stays `eurotronic_spzb0001`: renaming it would break existing config entries. The title names both models (en, fr, de).
- The page `docs/quirks/eurotronic_spzb0001.md` covers both models and both thermostat types, the Zigbee2MQTT reporting prerequisite, and the coupling of the Comet.
- `CHANGELOG.md`: entry under `## [Unreleased]` / `### Added`.

## Capabilities

### New Capabilities
- `eurotronic-trv-mode`: detection of the Eurotronic Spirit and Comet under Zigbee2MQTT, and the `trv_mode` kept in line with the valve control of VTherm for `over_climate` with direct valve control and for `over_valve`. No main spec exists yet for the Spirit; this change writes it for both models.

### Modified Capabilities

## Impact

- `custom_components/vtherm_quirks/quirks/eurotronic_spzb0001.py`: `match_device` (done), title (done), `underlying_types` and `vtherm_scopes`, the wanted mode for `over_valve`, the re-application of the opening, `check_configuration` for `over_valve`, and the correction logic after a `heat` command (timer started by the existing `async_before_underlying_hvac_mode` hook, which already gets `command_cause` and `current_hvac_mode`; window of tolerance; separate budget; loop signature), plus the configuration warning in `check_configuration`.
- `custom_components/vtherm_quirks/const.py`: the VTherm key `repair_incorrect_state`. The three translations: the text of the new warning, and a check of the text of `trv_mode_keeps_changing`.
- The behavior of the Spirit changes too (decision 11 of the design): the quirk writes no `trv_mode` while an `over_climate` VTherm is `off` (startup, valve commands, reported mode), for the Spirit and the Comet alike; it still writes before VTherm leaves OFF. Some existing Spirit tests must change, and the page of the quirk changes its sentence on the mode kept at `1` while VTherm is off. The Spirit coupling `system_mode` / `trv_mode` is a hypothesis, to confirm in the real test.
- `manager.py`, `base.py`, the other quirks and the manifest minimum of `vtherm_api` do not change (the hook and its `command_cause` argument exist already).
- `custom_components/vtherm_quirks/quirks/__init__.py` and the config flow: no change expected (`over_valve` scope and `valve` underlying type exist already); to verify with a test.
- `custom_components/vtherm_quirks/translations/{en,fr,de}.json`: title (done), repair texts if a new issue is added.
- `tests/quirks/test_eurotronic_spzb0001.py`, and the registry and config flow tests if they list the scopes of the quirk.
- `docs/quirks/eurotronic_spzb0001.md` (English only: the other quirk pages exist in English only), `README.md`, `README.fr.md`, `README.de.md`, `CHANGELOG.md`.
- No new dependency, no change to existing config entries.

## Out of scope

- Writing `trv_mode` on every valve command. Rejected: more Zigbee traffic and more battery wear; and VTherm sends no valve hook for `over_valve` anyway.
- ZHA (no `trv_mode` or `valve_position` entity).
- Configuring the Zigbee2MQTT reporting from the quirk: the user does it in Zigbee2MQTT.
- Fixing the firmware coupling. The quirk can only work around it.
- The Comet Zero `CoZB_dha`.
