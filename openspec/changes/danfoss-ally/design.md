# Design

## Context

The quirk takes over the external temperature of the device and raises the repair `sync_device_internal_temp` when VTherm also synchronizes it. The Danfoss Ally converter of Zigbee2MQTT (`danfoss.ts`) exposes `external_measured_room_sensor` (valueMin -8000, valueMax 3500, no scaling: the unit is 0.01 °C) and `radiator_covered`. See proposal.md for the motivation.

## Goals / Non-Goals

**Goals:**
- A correct scaled value, kept fresh, with one writer only.

**Non-Goals:**
- Fixing the unit inside the core of VTherm.
- Managing `radiator_covered`.

## Decisions

- **The quirk is the single writer, and the VTherm synchronization is disabled.** Alternative: intercept the core write and scale it. Rejected: the quirk hooks do not cover the synchronization write.
- **Refresh every 25 minutes.** The valve forgets the value after 35 minutes in Room Sensor Mode and 3 hours in Auto Offset Mode, so one delay covers both. Danfoss advises writing at most every 5 minutes or every 0.1 °C, so a change also triggers a write, no more often than every 5 minutes.
- **Detection by Zigbee2MQTT identifiers.** The converter and the device page of Zigbee2MQTT (`danfoss.ts`, `014G2461`) name the model `014G2461` (white-label `014G2463`, Popp `701721`) and the Zigbee model ids `eTRV0100`, `eTRV0101`, `eTRV0103`, `eT093WRO` and `eT093WRG` (the two last ones are the Popp). `match_device` mirrors the way the other quirks match a device by model and model id: it requires a Zigbee2MQTT device, then compares `device.model` and `device.model_id` in upper case, as an exact value or as a model ending with `(<model>)`. The bare name `Ally` is not used: it is the marketing name, not an identifier of the converter. How these values appear in the Home Assistant registry is not verified on a real device.
- **The value written is the room temperature of the VTherm.** It is `current_temperature` of the thermostat runtime of `vtherm_api` (the room temperature VTherm regulates on), never the setpoint or the `local_temperature` of the valve. The quirk reads it from the runtime itself. When it is `None`, the quirk writes nothing: a refresh with an unknown temperature must not send `0`, which the valve would read as 0 °C, or `-8000`.
- **The quirk writes once at startup, when the room temperature is known.** The valve may have forgotten its value while Home Assistant or the quirk was stopped, so waiting for the first change or for the 25 minutes refresh would leave it on its own sensor. The startup write uses the same rules as the others: nothing is written when the temperature is unknown, and the same bounds apply. It starts the 5 minutes and the 25 minutes delays like any other write.
- **The quirk never writes `-8000`.** `-8000` is the "disabled" value of the valve: writing it would switch off the function the quirk exists for. The upper bound clamps to `3500`. A value below `-7999` is skipped, not clamped: a room below -79.99 °C is a sensor fault, and a clamped value would feed the valve false data, while skipping lets the valve fall back to its own sensor.

## Risks / Trade-offs

- The entity name of the external sensor in Home Assistant is not verified → find it by role, as the other quirks do, and ask the reporter of #25 to confirm it on his valves.
- Value range: the converter allows -8000 to 3500, and -8000 means "disabled" → write `3500` at most, and skip any value below `-7999` instead of writing `-8000`.
- Unknown room temperature (sensor lost, VTherm starting, so also at the startup write) → write nothing and keep the previous value on the valve, which falls back to its own sensor after 35 minutes or 3 hours.
- Detection identifiers come from Zigbee2MQTT only → a device shown differently in Home Assistant (for example a model name with the description) is covered by the `(<model>)` form, anything else is verified with the reporter of #25.
- No Ally is available to the maintainer → the quirk can only be tested with fakes until the reporter tests a beta.

## Open Questions

- Does the reporter prefer to write the pull request himself? He offered in #25.
- Are the entity names stable between Zigbee2MQTT versions?
- What do `device.model` and `device.model_id` contain in Home Assistant for a real Ally under Zigbee2MQTT (and for the Popp `701721`)?
