# Design

## Context

The quirk is the writer of the scaled external temperature of the device. It raises the repair `sync_device_internal_temp` when VTherm also synchronizes it; the user must disable that synchronization. The Danfoss Ally converter of Zigbee2MQTT (`danfoss.ts`) exposes `external_measured_room_sensor` (valueMin -8000, valueMax 3500, no scaling: the unit is 0.01 °C) and `radiator_covered`. See proposal.md for the motivation.

## Goals / Non-Goals

**Goals:**
- A correct scaled value, kept fresh, with one writer only.

**Non-Goals:**
- Fixing the unit inside the core of VTherm.
- Managing `radiator_covered`.

## Decisions

- **The quirk writes the scaled value, and the user disables the VTherm synchronization.** The quirk does not disable the synchronization: it only raises the repair `sync_device_internal_temp`, and it does not pause its writes while the option is on. While it is on, VTherm writes degrees (for example `21`) and the quirk writes hundredths (`2100`) to the same number, so the valve alternates between the two and its behaviour is undefined. Alternative: intercept the core write and scale it. Rejected: the quirk hooks do not cover the synchronization write.
- **Refresh every 25 minutes.** The valve forgets the value after 35 minutes in Room Sensor Mode and 3 hours in Auto Offset Mode, so one delay covers both. A change of 0.1 °C also triggers a write, no more often than every 5 minutes. The 5 minutes is the figure the converter (`danfoss.ts`) gives for Room Sensor Mode (`radiator_covered` true). In Auto Offset Mode (the default) it advises at most one write every 30 minutes or at each 0.1 °C change. The quirk does not read `radiator_covered`, so it keeps the 5 minutes for both modes: this is a decision of the owner, and with an exposed radiator it costs some battery.
- **Detection by Zigbee2MQTT identifiers.** The converter and the device page of Zigbee2MQTT (`danfoss.ts`, `014G2461`) name the model `014G2461` (white-label `014G2463`, Popp `701721`). In the Home Assistant discovery of Zigbee2MQTT (`lib/extension/homeassistant.ts`), the device payload has `model = definition.description` (`Ally thermostat`) and `model_id = definition.model` (`014G2461`), so the model id is the usual match. The Zigbee model ids of the valve (`eTRV0100`, `eTRV0101`, `eTRV0103`, `eT093WRO`, `eT093WRG`) are not sent there and never reach the registry, so the quirk does not list them. `match_device` mirrors the way the other quirks match a device by model and model id: it requires a Zigbee2MQTT device, then compares `device.model` and `device.model_id` in upper case, as an exact value or as a value ending with `(<model>)` (the form of older Zigbee2MQTT versions). The bare name `Ally` is not used: it is the marketing name, not an identifier of the converter. This is read in the sources, not verified on a real device.
- **The value written is the room temperature of the VTherm.** It is `current_temperature` of the thermostat runtime of `vtherm_api` (the room temperature VTherm regulates on), never the setpoint or the `local_temperature` of the valve. The quirk reads it from the runtime itself. When it is `None`, the quirk writes nothing: a refresh with an unknown temperature must not send `0`, which the valve would read as 0 °C, or `-8000`.
- **The quirk writes once at startup, when the room temperature is known.** The valve may have forgotten its value while Home Assistant or the quirk was stopped, so waiting for the first change or for the 25 minutes refresh would leave it on its own sensor. The startup write uses the same rules as the others: nothing is written when the temperature is unknown, and the same bounds apply. It starts the 5 minutes and the 25 minutes delays like any other write.
- **The quirk does not count a write to an unavailable valve as done.** Home Assistant drops an unavailable entity silently in an entity service call: `number.set_value` raises nothing and sends nothing. Before a write, the quirk reads the state of the external sensor entity; when it is missing or `unavailable`, it skips the write and leaves the last written value and the due flag unchanged, so the same value is written at the next trigger. The first skipped write of an unavailable period is logged as a warning, the next ones are not, and the warning is armed again when the entity is available. No repair is raised. When the entity comes back (from `unavailable`), the quirk checks again whether a write is due and writes it, within the 5 minutes rule. A state `unknown` is not skipped: the entity is available and Home Assistant calls the service.
- **A failed `set_value` is logged and retried.** The failure is logged as a warning and the last written value is forgotten, so the next change of the VTherm state after the 5 minutes writes again, even under 0.1 °C (a change inside the 5 minutes is written when they end). Without a change, the refresh writes after 25 minutes.
- **Writes run one at a time.** A refresh, a reset reported by the valve and the startup write skip the 5 minutes delay, so two writes can start together, and the one that ends last would set the remembered value. A lock makes a write wait for the one in flight: they end in the order they started, so the last value remembered is the latest. Alternative: a flag that marks a write as due and runs it after the one in flight. Rejected: it needs more state than the lock for the same result.
- **A value too large to scale is clamped.** A finite temperature such as `1e308` overflows when multiplied by 100, and `round()` of an infinity raises `OverflowError`. The quirk checks the scaled value: an overflow to `+inf` gives `3500` like any value above the upper bound, and `-inf` is below the lower bound and is skipped. `round()` rounds half to even, which the quirk keeps.
- **The quirk never writes `-8000`.** `-8000` is the "disabled" value of the valve: writing it would switch off the function the quirk exists for. The upper bound clamps to `3500`. A value below `-7999` is skipped, not clamped: a room below -79.99 °C is a sensor fault, and a clamped value would feed the valve false data, while skipping lets the valve fall back to its own sensor.

## Risks / Trade-offs

- The entity name of the external sensor in Home Assistant is not verified → find it by role, as the other quirks do, and ask the reporter of #25 to confirm it on his valves.
- Value range: the converter allows -8000 to 3500, and -8000 means "disabled" → write `3500` at most, and skip any value below `-7999` instead of writing `-8000`.
- Unknown room temperature (sensor lost, VTherm starting, so also at the startup write) → write nothing and keep the previous value on the valve, which falls back to its own sensor after 35 minutes or 3 hours.
- Detection identifiers come from the sources of Zigbee2MQTT only → a device shown differently in Home Assistant (for example a model written with the description) is covered by the `(<model>)` form, anything else is verified with the reporter of #25.
- The 5 minutes between change-triggered writes is the Room Sensor Mode figure, and the quirk does not read `radiator_covered` → with an exposed radiator (Auto Offset Mode) the valve receives more writes than Danfoss advises there and uses some more battery. Accepted for now.
- The VTherm synchronization is on in spite of the repair → both writers write to the same number and the valve alternates between a value in degrees and one in hundredths. The quirk does not pause, the user must disable the option.
- The valve or Zigbee2MQTT is offline → writes are skipped until the entity is available again (the valve forgets the value anyway).
- No Ally is available to the maintainer → the quirk can only be tested with fakes until the reporter tests a beta.

## Open Questions

- Should the quirk read `radiator_covered` and use 30 minutes in Auto Offset Mode?
- Are the entity names stable between Zigbee2MQTT versions?
- What do `device.model` and `device.model_id` contain in Home Assistant for a real Ally under Zigbee2MQTT (and for the Popp `701721`)?
