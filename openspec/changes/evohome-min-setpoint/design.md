# Design

## Context

- vtherm_api provides `InterfaceSetpointModifier` (since 0.8.0): a feature manager that defines `adjust_regulated_temperature(desired, regulation_step, command_cause)` can change the temperature before it is sent. The manifest already requires vtherm_api >= 0.9.0.
- The feature manager of this plugin (`manager.py`) is created once per VTherm and forwards the three underlying hooks to one quirk per underlying. Quirks only define the hooks they need.
- The new hook is synchronous and has no entity id: it applies to the whole VTherm.
- The core calls it before adding the device offset, rounding to `regulation_step` and filtering small changes. It sends the result before the switch from OFF to heat, so the valve does not start on its stored setpoint.

## Goals / Non-Goals

**Goals:**
- A floor on the regulated temperature, with no change to VTherm itself.
- Same structure as the other quirks (roles, options, docs, tests).

**Non-Goals:**
- Changing RAMSES CC or the 25 °C wake-up setpoint it uses.
- Handling the HVAC mode of the zone.
- Restricting the floor to one underlying of a VTherm with several.

## Decisions

1. **Forward the setpoint hook in the manager.** `manager.py` gets a synchronous `adjust_regulated_temperature`. It calls the same method on each started and configured quirk that defines it, passing the value from one to the next, and returns the final value. A quirk exception is logged and the previous value is kept, like the other hooks. Alternative: a second feature manager only for this quirk. Rejected: it would duplicate the registration and the quirk lifecycle.
2. **Default 6 °C, minimum accepted 5.5 °C.** The issue reports that 6 °C works. 5.5 °C is the lowest value that leaves the frost-protection state, as stated in the issue; the exact limit is unverified on hardware.
3. **Detection by device registry.** `match_device` accepts a device linked to the `ramses_cc` config entry. Entity ids such as `climate.honeywell_controller_zone_*` (used in the local patch of the issue) are not used, because the user can rename them.
4. **No role entity.** The quirk needs only the climate entity, so `entity_roles` stays empty.

## Risks / Trade-offs

- [The hook runs before the device offset: a negative offset could bring the sent value under the minimum] → document it, and keep the offset at 0 for Evohome. Check whether an `over_climate` offset applies without a calibration entity.
- [A VTherm with several underlyings applies the floor to all of them] → document it; Evohome zones are one underlying per VTherm in practice.
- [`regulation_step` rounding could lower a value such as 5.9 under the minimum] → apply the floor to a value already compatible with the step, and test with steps 0.1, 0.5 and 1.
- [Device registry data of RAMSES CC is not checked on a real installation] → manual selection stays available; ask the issue author for a device dump.

## Open Questions

- Exact manufacturer and identifiers of a RAMSES CC zone in the Home Assistant device registry (needed only to tune detection).
