# Eurotronic Spirit Zigbee and Comet Zigbee

The `eurotronic_spzb0001` quirk keeps the TRV mode of the Eurotronic Spirit Zigbee (SPZB0001) and Comet Zigbee (COZB0001) in line with the valve control of Versatile Thermostat (VTherm), under Zigbee2MQTT.

## Why a quirk

The Spirit and the Comet share one Zigbee2MQTT converter. The quirk id keeps the name of the Spirit so that existing configurations keep working. Both have two modes, set by their `trv_mode` select:

| `trv_mode` | Effect |
|---|---|
| `1` | The valve follows `valve_position` (0 to 255) |
| `2` | The TRV regulates on its own setpoint and ignores `valve_position` (default) |

VTherm drives the valve by writing `valve_position`, which does nothing in mode 2. A battery pull resets `trv_mode` to `2`.

## Supported setups

| Integration | Requirement |
|---|---|
| Zigbee2MQTT | Device `SPZB0001` (Spirit) or `COZB0001` (Comet), with its `trv_mode` and `valve_position` entities |

In Home Assistant a Comet shows the model "Comet Zigbee wireless heater thermostat" and the model id `COZB0001`; the quirk detects it by that model id. ZHA exposes neither `trv_mode` nor `valve_position`: it is not covered.

| Thermostat type | Underlying | Mode kept |
|---|---|---|
| `over_valve` | the `valve_position` number of the device | always `1` |
| `over_climate` with direct valve control | the climate entity of the device | `1` |
| `over_climate` without direct valve control | the climate entity of the device | `2` |

`over_valve` is the simplest setup with a Comet: VTherm (for example with SmartPI) only writes `valve_position` and never sends `off` or `heat` to the device, so the coupling described below does not happen.

## Reporting in Zigbee2MQTT

The quirk only sees a reset of `trv_mode` (battery pull, power loss) if Zigbee2MQTT reports `trv_mode` (and `valve_position`) from the device: configure the reporting of these two attributes in Zigbee2MQTT. Even then, a reset is seen only at the next report, up to the maximum reporting interval (about 10 minutes with a maximum of 600 s), and the state in Home Assistant can be stale until then.

Without the reporting, the state of these two entities in Home Assistant is the last value written, and the quirk writes `trv_mode` again only:

- at the next Home Assistant startup;
- for `over_climate`, when the thermostat leaves OFF and after a `heat` command of VTherm (see below).

Until then the valve ignores `valve_position`. The quirk does not write `trv_mode` on every valve command: it would add Zigbee traffic and wear the batteries.

## Behavior

The quirk checks and writes the mode:

- at startup;
- when the `trv_mode` select changes (a reset reported by Zigbee2MQTT);
- for `over_climate`: when the thermostat leaves OFF (always written: the TRV may have rebooted or had its batteries changed while off), after the valve commands of VTherm (always written on a startup or repair command), and after a `heat` command (see "Comet on over_climate").

After a switch to `1`, the opening is written again on `valve_position`: the last opening of VTherm for `over_climate`, the current state of `valve_position` for `over_valve`.

**While VTherm is off (`over_climate`)**, the quirk writes nothing, for the Spirit and the Comet alike, whatever the trigger (startup, valve command, reported mode). It writes the mode when VTherm leaves OFF, after the hvac_mode: with the direct valve control, at the first valve command that VTherm sends after `heat`, so the TRV takes `heat` first, then `trv_mode`. Without the direct valve control VTherm sends no valve command, and `trv_mode` 2 is written just before the hvac_mode. At startup, the quirk also waits until the state of the thermostat is known. An `over_valve` thermostat is not concerned: the quirk keeps the mode on `1` there at any time, because VTherm tells the quirk nothing when it leaves OFF.

A mode written is not written again within 10 s. After 3 corrections in an hour, the quirk stops and raises a repair issue, until the thermostat leaves OFF. A correction is a write after a reported mode or a valve command; the writes after a command of VTherm are not counted (they have their own limit, below).

## Comet on over_climate

On a Comet (one device observed, firmware `00560210`, one run each) the system mode and the TRV mode are coupled in the device:

- `system_mode: off` and `system_mode: heat` set `trv_mode` to `2`;
- `trv_mode: 1` sets `system_mode` to `auto`.

So each `heat` or `off` command of VTherm takes the valve out of direct control, and the device then shows `auto` while VTherm wants `heat`. The Spirit is treated the same way (the coupling is measured on the Comet only; for the Spirit it is not confirmed).

What the quirk does with `over_climate` and direct valve control, for both models:

- When VTherm leaves OFF, the TRV gets `heat` (it goes to mode 2), then `trv_mode` `1` at the first valve command (it goes to `auto`): one write.
- About 5 seconds after a `heat` command of VTherm while it is on, it writes `trv_mode` `1` and the opening again, even when Home Assistant still shows `1` (the reporting may lag). Two commands within the delay give one write.
- After an `off` command it writes nothing: the Comet stays `off` with `trv_mode` `2`.
- During 30 seconds after a command, a reported `trv_mode` `2` is neither counted nor corrected at once.
- A command that carries a cause (the plugin Follow Device Changes, or the tracking of device changes by VTherm) is ignored: no write after it.
- The writes after a command are limited: at least 60 seconds between two, at most 10 in an hour. Beyond, the quirk stops with the repair issue.
- When VTherm sends the same mode again while the device shows `auto`, the quirk counts it. At the third time in 6 hours (the fourth identical command) it stops with the repair issue, until the thermostat leaves OFF. A normal alternation such as `heat`, `off`, `heat` (window detection) does not count.

The quirk never sends a hvac_mode itself.

These delays are first guesses, to adjust after tests on real devices.

### Settings to keep off with a Spirit or a Comet on over_climate

- **Repair incorrect state** (`repair_incorrect_state`, in the advanced settings of VTherm or of its central configuration): VTherm sees the device in `auto` while it wants `heat` and sends `heat` again on every cycle, which starts the coupling again.
- **Follow underlying changes** (the switch of older VTherm versions) or the plugin **Follow Device Changes**: it adopts the `auto` shown by the device, so VTherm leaves `heat`.

The quirk raises the repair issue `comet_loop_settings` when one of them is on.

**Remaining risk:** a `heat` sent again and again from outside (an automation, a schedule), for example every 10 minutes, counts as a repeated command: after the fourth one the quirk stops with the repair issue `trv_mode_keeps_changing`.

## Settings of the VTherm

- `over_valve`: the underlying is the `valve_position` entity of the device. Nothing else to set for the quirk.
- `over_climate` with the direct valve control:
  - opening degree entity: `valve_position`;
  - no closing degree entity;
  - max opening degree: empty, or 255. VTherm then scales the opening to the maximum of `valve_position`. With 100, the valve never opens more than about 39 %.
  - with a Spirit or a Comet: see "Settings to keep off".

The `valve_position` range is 0 to 255 for both models (see the page of each device on zigbee2mqtt.io).

If you used the SPZB0001 fix of Better Thermostat, remove it: both would write `trv_mode`.

## Repair issues

| Issue | Meaning |
|---|---|
| `trv_mode_keeps_changing` | The quirk stopped: the TRV left the wanted mode 3 times in an hour, or VTherm sent the same mode again while the TRV was in `auto`, or sent commands too often. It starts again when the thermostat leaves OFF. |
| `comet_loop_settings` | A Spirit or a Comet on `over_climate` with direct valve control, with "Repair incorrect state" or "Follow underlying changes" / Follow Device Changes on. Turn them off. |
| `valve_scale_percent` | VTherm drives `valve_position` on a 0 to 100 scale while it goes up to 255. Empty the max opening degree of the VTherm. |
| `closing_entity_not_supported` | A closing degree entity is configured in the VTherm: the device has none. |
| `opening_entity_mismatch` | The opening degree entity of the VTherm is not `valve_position`. |
| `entity_disabled` | `trv_mode` or `valve_position` is disabled. |

The checks of the opening, closing and scale do not apply to `over_valve`.

## Limits

Not checked on a real device yet:

- the coupling on the Spirit, and on other Comet firmware versions;
- what the Comet does on `system_mode: auto` (does `trv_mode` stay `1`?);
- whether the Comet keeps its `valve_position` after a reset of the mode;
- what the valve does in `trv_mode` `2` while VTherm is off: this page does not promise it stays closed;
- whether `system_mode = heat`, which Zigbee2MQTT writes as the boost flag, opens the valve fully in mode 1.

The scale check reads an internal attribute of VTherm (`vtherm_over_climate_valve`). Without it, it falls back to the highest opening VTherm sent. For `over_valve` there is no scale check: a `valve_position` up to 255 driven on a 0 to 100 scale opens at about 39 % at most.
