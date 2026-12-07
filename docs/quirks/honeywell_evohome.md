# Honeywell Evohome
The `honeywell_evohome` quirk keeps the temperature that Versatile Thermostat (VTherm) sends to an Honeywell Evohome zone at or above a minimum, so that the zone never falls into its 5 °C frost-protection state while VTherm heats.
## Covered devices
| Integration | Device |
|---|---|
| RAMSES CC | Evohome zones (for example a thermostatic valve HR92). Any device of the `ramses_cc` integration is proposed. |
The way RAMSES CC registers its zones in the Home Assistant device registry has been read in its sources but not checked on a real installation. If the quirk is not proposed for your zone, choose it by hand and report the manufacturer, model and identifiers of your device.
## Why a quirk
A zone switches to the HVAC mode `off` when it receives the 5 °C frost-protection setpoint. When VTherm regulates the zone and computes 5 °C, the zone reports `off`, VTherm asks for `heat`, RAMSES CC sends its wake-up setpoint, VTherm sends 5 °C again, and the loop repeats.
## Behavior
- VTherm computes a regulated temperature below the minimum: the zone receives the minimum. For example 5 °C becomes 6 °C and the zone stays in `heat`.
- VTherm computes a temperature at or above the minimum: it is sent unchanged.
- The target temperature shown by VTherm is not changed. Only the temperature sent to the zone is raised.
- VTherm is off: the quirk raises nothing and does not interfere with the `off` command.
- The quirk never changes the HVAC mode of the zone.
- The core rounds the result to its regulation step. The quirk raises the minimum to the next multiple of that step, so that the rounding cannot bring it back under the minimum. With a minimum of 5.5 °C and a step of 1 °C, the zone receives 6 °C.
- If the zone reports a maximum temperature below the minimum, the maximum is used.
The quirk has no entity to choose.
## Settings of the VTherm
- Thermostat type: `over_climate`.
- Do not regulate with the internal temperature of the device. The core adds that offset after the quirk, so a negative offset could bring the sent temperature under the minimum.
## Options
| Option | Default | Meaning |
|---|---|---|
| Minimum temperature sent (`min_setpoint`) | 6 °C | Lowest temperature sent to the zone. From 5.5 °C to 30 °C, in steps of 0.5 °C. |
## Limits
- The lowest value that leaves the frost-protection state, 5.5 °C, comes from a user report and has not been checked on hardware.
- A VTherm with several underlying climates applies the minimum to all of them. Evohome zones are one underlying per VTherm in practice.
- The wake-up setpoint of RAMSES CC is not changed by this quirk.
