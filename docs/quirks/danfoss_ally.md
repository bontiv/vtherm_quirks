# Danfoss Ally

The `danfoss_ally` quirk gives the room temperature of Versatile Thermostat (VTherm) to a Danfoss Ally radiator valve under Zigbee2MQTT, in the unit the valve expects. It writes the external sensor of the valve only. It never writes the position, the setpoint or the HVAC mode.

> **Not tested on a real valve.** This quirk was written and tested with simulated entities only. The `model` and `model_id` that Home Assistant shows for an Ally, and the name of the external sensor entity, are read in the sources of Zigbee2MQTT and not verified on a device. Please report what you see on your valves in issue #25.

## Why a quirk

The Ally takes the external room temperature in hundredths of a degree: `external_measured_room_sensor` is `2100` for 21 °C. The option "synchronize device internal temperature" of VTherm writes degrees. At 21 °C the valve receives `21`, reads 0.21 °C, and stays almost fully open. See issue #25.

The valve also forgets the external temperature: after 35 minutes in Room Sensor Mode, after 3 hours in Auto Offset Mode.

## Covered devices

The quirk is offered for a Zigbee2MQTT device whose:

- model is `014G2461` (Danfoss Ally), `014G2463` (Danfoss white label) or `701721` (Popp), or
- model id is `eTRV0100`, `eTRV0101`, `eTRV0103`, `eT093WRO` or `eT093WRG` (the last two are the Popp).

The comparison ignores the case. A model written `<description> (<model>)` matches too. The name `Ally` alone is not used, and no other Danfoss model is covered. ZHA is not covered: the attribute and its scaling are not verified there.

The thermostat type is `over_climate`.

## Behavior

- **Value.** The quirk writes `current_temperature` of the thermostat (the room temperature VTherm regulates on, not the setpoint and not the `local_temperature` of the valve) in hundredths of a degree, rounded to an integer: 21.0 °C gives `2100`, 21.34 °C gives `2134`. It writes to the `number` entity `external_measured_room_sensor` of the valve.
- **Bounds.** The value never goes above `3500` (35 °C: 36 °C gives `3500`). `-8000` disables the external sensor of the valve, so the quirk never writes it. A temperature that scales below `-7999` (under -79.99 °C) is a sensor fault: the quirk writes nothing, so that the valve falls back to its own sensor when it forgets the old value. -79.99 °C gives `-7999`.
- **Unknown temperature.** When the room temperature is unknown or unavailable, nothing is written, neither `0` nor `-8000`. The quirk writes again at the next change or refresh once the temperature is known.
- **When.**
  - once when the quirk starts, if the room temperature is known;
  - every 25 minutes, so before the valve forgets the value;
  - when the temperature changed by 0.1 °C or more since the last write, and at least 5 minutes after the last write (Danfoss advises one write per 5 minutes or per 0.1 °C at most). A change that comes sooner waits for the end of the 5 minutes, and the temperature at that time is written;
  - when the valve reports the external sensor as `-8000` (it forgot the value): the quirk writes the current temperature at once.
- A write that fails is logged and tried again at the next change after the 5 minutes, or at the next refresh.

## Settings of the VTherm

- **Disable "Synchronize device internal temperature"** in the thermostat. The quirk is the only writer of the external sensor: with both on, the unscaled value of VTherm would overwrite the scaled one. The quirk raises the repair `sync_device_internal_temp` when it is on.
- `radiator_covered` stays your choice on the valve: the quirk does not touch it.

## Entity

| Role | Entity | Meaning |
|---|---|---|
| `external_measured_room_sensor` | `number.<valve>_external_measured_room_sensor` | External room temperature, in 0.01 °C. Found by its Zigbee2MQTT name, to check in the config flow. |

The quirk has no option.

## Repair issues

| Issue | Severity | Meaning |
|---|---|---|
| `sync_device_internal_temp` | warning | The synchronization of the device temperature is on in VTherm. Turn it off: the quirk writes the external temperature itself. |

## Limits and risks

- **Not tested on a real valve.** Please test a beta and report the `model`, the `model_id` and the entity name that Home Assistant shows.
- **Detection.** If Home Assistant shows another model or model id than the ones above, the quirk is not offered.
- **A temperature below -79.99 °C is not written.** The valve keeps the old value until it forgets it.
- **The valve keeps the last value** while the room temperature is unknown. It falls back to its own sensor after 35 minutes or 3 hours.
