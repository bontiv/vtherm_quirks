# Proposal

## Why

The Danfoss Ally (model `014G2461`, Zigbee2MQTT) takes the external room temperature in hundredths of a degree: `external_measured_room_sensor` is `2100` for 21 °C. The option "synchronize device internal temperature" of VTherm writes degrees. When the room is at 21 °C, the valve receives `21`, which it reads as 0.21 °C, so it stays almost fully open. See issue #25, and the discussion in jmcollin78/versatile_thermostat#2386 it comes from.

## What Changes

- Add a quirk `danfoss_ally` for the Danfoss Ally under Zigbee2MQTT, detected by the Zigbee2MQTT model (`014G2461`, `014G2463`, `701721`) or model id (`eTRV0100`, `eTRV0101`, `eTRV0103`, `eT093WRO`, `eT093WRG`).
- The quirk writes the current room temperature of VTherm to the external sensor of the valve in hundredths of a degree, and keeps it fresh, since the valve forgets it after 3 hours (or 35 minutes in Room Sensor Mode).
- The quirk writes once when it starts, if the room temperature is known, without waiting for a change or the refresh delay.
- The quirk writes nothing when the room temperature is unknown (at startup too), and never writes `-8000`, the value that disables the external sensor.
- The quirk raises a repair when the synchronization of the device temperature is enabled in VTherm because the two writers would fight.
- Add translations (en, fr, de), tests and a page `docs/quirks/danfoss_ally.md`.

## Non-goals

- No valve position control and no change to the setpoint or the HVAC mode.
- No ZHA support in this change (the attribute and its scaling are not verified there).
- No handling of other Danfoss models.
- No `radiator_covered` management: it stays a user choice on the valve.

## Capabilities

### New Capabilities
- `danfoss-ally`: the quirk for the Danfoss Ally, its detection, the scaled external temperature and its refresh.

### Modified Capabilities

## Impact

- New module `custom_components/vtherm_quirks/quirks/danfoss_ally.py`.
- Translations, README quirk lists, new docs page, tests.
- No new dependency and no change to the base classes.
- The reporter of #25 offered to write and test a pull request. This change is a plan to agree on before anyone codes.
