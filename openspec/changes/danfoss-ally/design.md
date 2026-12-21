# Design

## Context

`sonoff_trv_zbt` already takes over the external temperature of a device and raises the repair `sync_device_internal_temp` when VTherm also synchronizes it. The Danfoss Ally converter of Zigbee2MQTT (`danfoss.ts`) exposes `external_measured_room_sensor` (valueMin -8000, valueMax 3500, no scaling: the unit is 0.01 °C) and `radiator_covered`. See proposal.md for the motivation.

## Goals / Non-Goals

**Goals:**
- A correct scaled value, kept fresh, with one writer only.

**Non-Goals:**
- Fixing the unit inside the core of VTherm.
- Managing `radiator_covered`.

## Decisions

- **The quirk is the single writer, and the VTherm synchronization is disabled.** Alternative: intercept the core write and scale it. Rejected: the quirk hooks do not cover the synchronization write. The same pattern as `sonoff_trv_zbt` applies.
- **Refresh every 25 minutes.** The valve forgets the value after 35 minutes in Room Sensor Mode and 3 hours in Auto Offset Mode, so one delay covers both. Danfoss advises writing at most every 5 minutes or every 0.1 °C, so a change also triggers a write, no more often than every 5 minutes.
- **Detection by model `Ally`.** Taken from the Zigbee2MQTT converter. How it appears in the Home Assistant registry is not verified on a real device.

## Risks / Trade-offs

- The entity name of the external sensor in Home Assistant is not verified → find it by role, as the other quirks do, and ask the reporter of #25 to confirm it on his valves.
- Value range: the converter allows -8000 to 3500 → bound the written value to that range.
- No Ally is available to the maintainer → the quirk can only be tested with fakes until the reporter tests a beta.

## Open Questions

- Does the reporter prefer to write the pull request himself? He offered in #25.
- Are the entity names stable between Zigbee2MQTT versions?
