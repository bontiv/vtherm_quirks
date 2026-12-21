# Proposal

## Why

The `moes_brt100` quirk confirms the setpoints that VTherm writes to the valve. It learns the last setpoint sent from the attribute `vtherm_over_climate.underlying_temperature_tracking` of the VTherm entity. VTherm 12.1.1 no longer publishes that attribute (Follow Device Changes moved out of the core). The quirk then sees no setpoint sent and confirms nothing, so a lost setpoint is never written again. `tuya_tv02` reads the same attribute and falls back to the target of VTherm. See issue #14.

`vtherm_api` 0.14.1 exposes `underlying_diagnostics` on the runtime of the thermostat: a read-only tuple with `last_sent_temperature` for each underlying.

## What Changes

- Read the setpoint last sent to the valve from `runtime.underlying_diagnostics` first. When the runtime has no entry for the valve, fall back to the legacy attribute `underlying_temperature_tracking` of the VTherm state (`.get("last_sent_temperature")`), which a core older than VTherm 12.1.1 still publishes. When neither has it, the setpoint is unknown (`None`) and a warning is logged once.
- Use it in `moes_brt100` and in `tuya_tv02`, through one shared method of the base quirk.
- With no source at all, nothing is confirmed in `moes_brt100`. `tuya_tv02` keeps its fallback to the target temperature.
- Update the docs of both quirks and the tests.

## Capabilities

### New Capabilities
- `vtherm-last-sent-setpoint`: where the quirks read the setpoint VTherm last sent to an underlying.

### Modified Capabilities

## Impact

- `custom_components/vtherm_quirks/quirks/base.py`: new helper and `BaseQuirk.last_sent_temperature`.
- `custom_components/vtherm_quirks/quirks/moes_brt100.py`, `tuya_tv02.py`.
- `tests/common.py`, `tests/quirks/test_moes_brt100.py`, `tests/quirks/test_tuya_tv02.py`.
- `docs/quirks/moes_brt100.md`, `docs/quirks/tuya_tv02.md`, `CHANGELOG.md`.
- No new dependency. The minimum `vtherm_api` in the manifest does not change: an older core keeps working through the legacy attribute.
