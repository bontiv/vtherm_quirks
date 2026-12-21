# Design

## Context

Before this change, `MoesBrt100Quirk._expected_setpoint` and `TuyaTv02Quirk._expected_setpoint` read `vtherm_over_climate.underlying_temperature_tracking.underlyings.<entity>.last_sent_temperature` from the state of the VTherm entity. The attribute is internal and was removed in VTherm 12.1.1. `vtherm_api` 0.14.1 defines `InterfaceUnderlyingDiagnosticsRuntime.underlying_diagnostics`: a tuple of `UnderlyingDiagnosticState` (frozen copies, read-only) with `entity_id` and `last_sent_temperature`. Contract: `documentation/tech-docs/follow-underlying-plugin-contract.md` of `vtherm_api`.

## Decisions

1. **One helper in `quirks/base.py`**, `_find_last_sent_temperature(hass, runtime, entity_id) -> (found, value)`, and one method `BaseQuirk.last_sent_temperature()` that both quirks call. Order of lookup: (1) the entry of the entity in `getattr(runtime, "underlying_diagnostics", ())`; (2) the legacy path `vtherm_over_climate.underlying_temperature_tracking.underlyings.<entity>.get("last_sent_temperature")` in the state of the VTherm entity, with `isinstance(dict)` guards at each level; (3) unknown. `value` goes through `to_float`, so a `None` or a string gives `None`. An entry found in a source is final: a bad value there is not replaced by the next source. No import of the class `InterfaceUnderlyingDiagnosticsRuntime`: it fails on an older `vtherm_api`. Alternative: drop the legacy path. Rejected: the manifest allows `vtherm_api>=0.13.1`, and a core older than VTherm 12.1.1 still publishes the attribute.
2. **Warning once.** When no source has an entry for the entity, `BaseQuirk.last_sent_temperature()` logs one warning per quirk instance (one per thermostat and underlying), kept in a flag of the instance. It is not repeated on each state change. An entry with a `None` value (VTherm has sent nothing yet) is not a warning.
3. **Same trigger as before.** `moes_brt100` still listens to the state of the VTherm entity and compares the new value with the last one seen; only the source changes. The event no longer carries the value, so the quirk reads the sources when the event fires (the state of VTherm is already updated when the event fires). Alternative: the hook `InterfaceUnderlyingCommandSentHook`. Rejected for this fix: it needs a new registration and a new contract level; the state listener already works and the confirmation re-reads the live value after 30 s.
4. **`tuya_tv02` uses the helper too.** It has the same dead read, hidden by its fallback to the target of VTherm, which can overwrite a wheel turn. Alternative: fix only MOES. Rejected: same root cause, a few lines.
5. **Manifest unchanged.** `vtherm_api>=0.13.1` stays. A core older than 0.14.1 publishes no `underlying_diagnostics`, and the quirk uses the legacy attribute. Raising the minimum could conflict with the pin of VTherm.

## Risks

- VTherm may not write its state after it sends a setpoint, so the listener sees no change. The 30 s check after the hook of a mode change and after the off setpoint still runs. Residual risk, to confirm on the installation of the reporter.
- `FakeRuntime` in the tests must expose `underlying_diagnostics`; the tests pin its shape from `vtherm_api` 0.15.0.
- The legacy attribute is an internal attribute and not a contract. It is a fallback only; if a core changes it, the setpoint is unknown and the warning tells why.
