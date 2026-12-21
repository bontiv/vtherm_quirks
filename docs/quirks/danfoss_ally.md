# Danfoss Ally

The `danfoss_ally` quirk gives the room temperature of Versatile Thermostat (VTherm) to a Danfoss Ally radiator valve under Zigbee2MQTT, in the unit the valve expects. It writes the external sensor of the valve only. It never writes the position, the setpoint or the HVAC mode.

> **Not tested on a real valve.** This quirk was written and tested with simulated entities only. The `model` and `model_id` that Zigbee2MQTT gives to Home Assistant, and the name of the external sensor entity, are read in the sources of Zigbee2MQTT and not verified on a device. Please report what you see on your valves in issue #25.

## Why a quirk

The Ally takes the external room temperature in hundredths of a degree: `external_measured_room_sensor` is `2100` for 21 °C. The option "synchronize device internal temperature" of VTherm writes degrees. At 21 °C the valve receives `21`, reads 0.21 °C, and stays almost fully open. See issue #25.

The valve also forgets the external temperature: after 35 minutes in Room Sensor Mode, after 3 hours in Auto Offset Mode.

## Covered devices

The quirk is offered for a Zigbee2MQTT device whose model id or model is `014G2461` (Danfoss Ally), `014G2463` (Danfoss white label) or `701721` (Popp).

Zigbee2MQTT gives Home Assistant the description as the model (for example `Ally thermostat`) and its own model as the model id (`014G2461`), so the model id is the one that matches. The Zigbee ids of the valve (`eTRV0100` and the like) are not given to Home Assistant, so they are not used. The comparison ignores the case. A value written `<description> (<model>)` matches too (older Zigbee2MQTT versions). The name `Ally` alone is not used, and no other Danfoss model is covered. ZHA is not covered: the attribute and its scaling are not verified there.

The thermostat type is `over_climate`.

## Behavior

- **Value.** The quirk writes `current_temperature` of the thermostat (the room temperature VTherm regulates on, not the setpoint and not the `local_temperature` of the valve) in hundredths of a degree, rounded to the nearest integer (half to even): 21.0 °C gives `2100`, 21.34 °C gives `2134`. It writes to the `number` entity `external_measured_room_sensor` of the valve.
- **Bounds.** The value never goes above `3500` (35 °C: 36 °C gives `3500`, and so does a value too large to scale). `-8000` disables the external sensor of the valve, so the quirk never writes it. A temperature that scales below `-7999` (under -79.99 °C) is a sensor fault: the quirk writes nothing, so that the valve falls back to its own sensor when it forgets the old value. -79.99 °C gives `-7999`.
- **Unknown temperature.** When the room temperature is unknown or unavailable, nothing is written, neither `0` nor `-8000`. The quirk writes again at the next change or refresh once the temperature is known.
- **When.**
  - once when the quirk starts, if the room temperature is known;
  - every 25 minutes, so before the valve forgets the value;
  - when the temperature changed by 0.1 °C or more since the last write, and at least 5 minutes after the last write. The 5 minutes is the figure Danfoss gives for Room Sensor Mode (`radiator_covered` on). In Auto Offset Mode, the default, it advises one write every 30 minutes at most, or at each 0.1 °C change. The quirk does not read `radiator_covered` and keeps the 5 minutes, so with an exposed radiator it uses some more battery. A change that comes sooner waits for the end of the 5 minutes, and the temperature at that time is written;
  - when the valve reports the external sensor as `-8000` (it forgot the value): the quirk writes the current temperature at once.
- A write that fails is logged and the quirk writes again at the next change of the thermostat after the 5 minutes (even under 0.1 °C), or at the next refresh.
- While the valve (or Zigbee2MQTT) is unavailable, nothing is written: Home Assistant drops a call to an unavailable entity without any error. The quirk logs one warning when this starts (not at every trigger, and again only after the valve was available), keeps the value to write and sends it at the next trigger, or when the valve is available again.
- Writes run one at a time: a write that starts while another is still running waits for it.

## Settings of the VTherm

- **You must disable "Synchronize device internal temperature"** in the thermostat. The quirk does not disable it and does not pause its own writes: it only raises the repair `sync_device_internal_temp` while it is on. With both on, VTherm writes degrees (`21`) and the quirk writes hundredths (`2100`) to the same number, so the valve alternates between the two and its behavior is undefined.
- `radiator_covered` stays your choice on the valve: the quirk does not touch it.

## Entity

| Role | Entity | Meaning |
|---|---|---|
| `external_measured_room_sensor` | `number.<valve>_external_measured_room_sensor` | External room temperature, in 0.01 °C. Found by its Zigbee2MQTT name, to check in the config flow. |

The quirk has no option.

## Repair issues

| Issue | Severity | Meaning |
|---|---|---|
| `sync_device_internal_temp` | warning | The synchronization of the device temperature is on in VTherm. You must turn it off: the quirk writes the external temperature itself and does not pause. |

## Limits and risks

- **Not tested on a real valve.** Please test a beta and report the `model`, the `model_id` and the entity name that Home Assistant shows.
- **The 5 minutes between writes is the Room Sensor Mode figure.** The quirk does not read `radiator_covered`. In Auto Offset Mode (default) Danfoss advises 30 minutes, so an exposed radiator costs some battery. Open question: read `radiator_covered` and use 30 minutes in Auto Offset Mode?
- **Detection.** If Home Assistant shows another model id or model than the ones above, the quirk is not offered.
- **A temperature below -79.99 °C is not written.** The valve keeps the old value until it forgets it.
- **The valve keeps the last value** while the room temperature is unknown. It falls back to its own sensor after 35 minutes or 3 hours.
