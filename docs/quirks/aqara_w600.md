# Aqara Radiator Thermostat W600

The `aqara_w600` quirk reduces the writes of the temperature offset of an Aqara W600 over Matter, and keeps the offset from running away. It applies when Versatile Thermostat (VTherm) calibrates the device from the room sensor. The quirk writes nothing itself: it only decides whether VTherm keeps the current offset or writes the new one.

> **Not field-tested yet.** The problem was measured on two real W600, but the quirk itself has only been tested with simulated devices.

## Why a quirk

Over Matter the W600 has no external temperature input, only a temperature offset. With "Synchronize device internal temperature" in calibration mode, VTherm computes this each time the room sensor changes, and at least every 30 minutes:

```text
offset = room - (reading - current_offset)
```

It writes the result when it differs from the current offset. Two things go wrong with this device:

- **It corrects a rounding error.** The W600 reports its temperature in steps of 0.5 °C, and the offset moves in steps of 0.1 °C. The reading can be 0.25 °C off, so the formula keeps finding something to correct. In a steady room: `2.0, 2.3, 2.1, 2.4, 2.2, 2.0, 2.3`. Two W600 on firmware 1.1.1.2 had 231 and 181 changes of the offset per day, over 4 days.
- **It can run away.** The formula expects a reading that already includes the current offset. If the device has not reported since the last write, the same correction is added again. On firmware 1.0.1.1, which reported only about every 15 minutes, the offset reached its limit of 12.7 within 2 minutes.

## Covered devices

A device of the Matter integration with the manufacturer `Aqara` and the model `Radiator Thermostat W600` (case and surrounding spaces are ignored). Other protocols are not covered: how the W600 identifies itself there is not verified.

The thermostat type is `over_climate`.

## Settings of the VTherm

- Turn on "Synchronize device internal temperature", then "Apply offset calibration" (the calibration mode).
- Select the temperature offset `number` of the W600 as the entity to synchronize.

## Entity

| Role | Entity | Meaning |
|---|---|---|
| `temperature_offset` | `number.<trv>_temperature_offset` | Temperature offset of the device. Found automatically, even when disabled: enable it if it is. |

The quirk has no option.

## Behavior

Each time VTherm has computed an offset, the quirk checks, in this order:

1. **The last correction is not visible yet.** The reading has not changed since the last correction, less than 16 minutes ago: the current offset is kept.
2. **The reading is as close as it can get.** It is within 0.25 °C of the room: the current offset is kept.
3. **Otherwise** VTherm writes the offset it computed.

On a Home Assistant in °F the tolerance is 0.5 °F, because climate temperatures are shown in whole degrees there.

The state of the quirk is lost when it is reloaded. The worst case is one extra correction.

## How to verify it

- In the history of the offset `number`, the changes per day drop.
- The temperature of the device stays close to the room sensor. It moves in steps of 0.5 °C, so a difference of 0.25 °C is normal.
- With the debug logs of `custom_components.vtherm_quirks`, each correction logs `reading …, room …: offset … -> …`.

## Repair issues

| Issue | Severity | Meaning |
|---|---|---|
| `w600_calibration_sync_off` | warning | "Synchronize device internal temperature" or its calibration mode is off in VTherm: the quirk does nothing. |
| `w600_old_firmware` | warning | The firmware is older than 1.1.1.2, the version the quirk was developed with. Only 1.0.1.1 (slow reports) and 1.1.1.2 (reports within seconds) are known. Update with the Aqara Home app. A version that cannot be read reports nothing. |

On one device, the firmware update made the W600 join again as a new Matter node, with duplicate entities ending in `_2`. If that happens, select the new entities in VTherm and in the quirk.

## Limits

- **A correction may not move the reading.** With a room at 20.2 °C and a device at 20.7 °C, the reading is 20.5. The correction of -0.3 gives 20.4, which still reads 20.5. The quirk cannot tell this from a late report, so the remaining 0.2 °C is corrected 16 minutes later.
- **A change of the room can wait too.** While a correction is not visible in the reading, the offset does not follow the room, for 16 minutes at most. A write that failed is retried after the same delay.
- **The offset can still move back and forth** when the difference is right at the limit of the tolerance and the room sensor moves by 0.1 °C. The changes are fewer than without the quirk, not zero.
- **Home Assistant in °F is not tested on a real device.** The offset stays in °C there unless its unit is changed in Home Assistant, while VTherm computes it from temperatures in °F, so each correction is 1.8 times too large. Set the unit of the offset entity to °F to avoid it.
- **The W600 never reports `heating`.** Its Matter `ThermostatRunningState` stays 0, so the central boiler of VTherm does not count it. No hook of a quirk can change that.
- The effect on the battery is not measured.
