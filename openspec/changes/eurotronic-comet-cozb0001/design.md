# Design

## Context

- Issue #12: three Comet COZB0001 under Zigbee2MQTT. `valve_position` needs `trv_mode` = 1, a battery pull resets it to 2, and the user had to configure extra reporting of `trv_mode` and `valve_position` in Zigbee2MQTT.
- Read in zigbee-herdsman-converters `src/devices/eurotronic.ts` (master): the Comet has the Zigbee2MQTT model `COZB0001`, description "Comet Zigbee wireless heater thermostat", and is matched by fingerprint `modelID: "SPZB0001"`, `manufacturerName: "Eurotronic"` plus a list of `dateCode` values. It uses the same `eurotronic_trv_mode` and `eurotronic_valve_position` converters as the Spirit (`zigbeeModel: ["SPZB0001"]`). Another model, `CoZB_dha` (Comet Zero), is a separate definition and is not in this change.
- Consequence: the Zigbee model id of a Comet is `SPZB0001`, like the Spirit. The current `match_device` already accepts `SPZB0001` in `model_id`, so a Comet may be detected today when Home Assistant exposes `model_id`. The page saying "not detected" is not checked on a real device.
- The quirk is `EurotronicSpzb0001Quirk`: `underlying_types` climate, scope `over_climate`, roles `trv_mode` (select) and `valve_position` (number).

## Goals / Non-Goals

**Goals:**
- Detect the COZB0001 by its model text, so detection no longer depends on `model_id` alone.
- Say in the documentation what the Comet needs (reporting) and what is not checked.

**Non-Goals:**
- `over_valve` (see the proposal).
- A new quirk, a new option, a change of the enforcement logic.
- The Comet Zero `CoZB_dha`.

## Decisions

1. **Extend the existing quirk, keep `quirk_id = "eurotronic_spzb0001"`.** Same converter, same entities, same behavior. Changing the id would orphan existing config entries and translations. Alternative: a second quirk `eurotronic_cozb0001`. Rejected: duplicated code and options for identical behavior. The id keeps the old name; the design and the docs say so.
2. **`match_device`: accept `SPZB0001` or `COZB0001`** in `model` or `model_id`, with the existing checks (manufacturer `EUROTRONIC`, Zigbee2MQTT). Matching stays tolerant (text contained, case-insensitive) because the exact `model` and `model_id` the Home Assistant device registry holds for a Comet are unverified: Zigbee2MQTT publishes the description with the model in `model`, and the Zigbee model id (`SPZB0001`) in `model_id`.
3. **Title** becomes "Eurotronic Spirit Zigbee SPZB0001 / Comet Zigbee COZB0001 (Zigbee2MQTT)" in `translations/en.json`, `fr.json`, `de.json` (key `eurotronic_spzb0001`, line 157) and in the class attribute `title`. Model names are not translated.
4. **Keep the enforcement logic.** The quirk writes `trv_mode` at startup, when the thermostat leaves OFF, after valve commands that differ, and when the select changes. The documentation states that, without Zigbee2MQTT reporting of `trv_mode` (and `valve_position`), a reset after a battery pull is only seen at the next Home Assistant startup or when the thermostat leaves OFF. Alternative: write `trv_mode` on every valve command. Rejected: more Zigbee traffic and more battery wear.
5. **Docs in English only for the quirk page**, as for every page in `docs/quirks/`. README tables exist in en, fr, de and each gets the new name. The "not detected" sentence in "Limits" is replaced by what is known.
6. **Test data.** Tests use the existing `make_device` helper with a Comet entry (`model` "Comet Zigbee wireless heater thermostat (COZB0001)", and a case with `model_id` "COZB0001"), next to the Spirit cases.

## Risks / Trade-offs

- [The exact registry values of a Comet are unverified] -> tolerant matching; ask the reporter for the device registry data (model, model id) of one Comet.
- [`over_climate` reported not working by the reporter] -> probably without direct valve control, where the quirk sets `trv_mode` 2 and nothing else is needed. To confirm with the reporter (open question).
- [Without Zigbee2MQTT reporting, a reset between two startups stays unseen] -> documented; not a quirk limit that code can remove.
- [Comet behavior in mode 1 not checked on hardware] -> stays listed under "Limits" of the page.

## Open Questions

- Does the reporter use `over_climate` with the direct valve control (opening entity = `valve_position`)?
- Which `model` and `model_id` does the reporter's Home Assistant device registry show for a Comet?
- ~~Is the Comet `valve_position` range 0 to 255 like the Spirit (scale check of the quirk)?~~ Resolved: yes, 0 to 255 on the [Zigbee2MQTT page of the COZB0001](https://www.zigbee2mqtt.io/devices/COZB0001.html), as for the SPZB0001. The scale check of the quirk applies unchanged.
- Resolved: the Comet has no `current_heating_setpoint` (only `occupied_heating_setpoint`, 8 to 28 °C against 5 to 30 °C on the Spirit). The quirk does not use any setpoint entity (roles: `trv_mode` and `valve_position` only; `git grep current_heating_setpoint` finds nothing in the code, tests and docs), so nothing changes.
