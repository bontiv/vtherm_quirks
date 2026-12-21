# Design

## Context

`MoesBrt100Quirk._last_sent` and `TuyaTv02Quirk._expected_setpoint` read `vtherm_over_climate.underlying_temperature_tracking.underlyings.<entity>.last_sent_temperature` from the state of the VTherm entity. The attribute is internal and was removed in VTherm 12.1.1. `vtherm_api` 0.14.1 defines `InterfaceUnderlyingDiagnosticsRuntime.underlying_diagnostics`: a tuple of `UnderlyingDiagnosticState` (frozen copies, read-only) with `entity_id` and `last_sent_temperature`. Contract: `documentation/tech-docs/follow-underlying-plugin-contract.md` of `vtherm_api`.

## Decisions

1. **One helper in `quirks/base.py`**, `last_sent_temperature(runtime, entity_id) -> float | None`. It uses `getattr(runtime, "underlying_diagnostics", ())`, picks the entry with the entity id and returns `to_float(last_sent_temperature)`. No `isinstance` check and no import of the class: a runtime without the property and a bad value both give `None`. Alternative: import `InterfaceUnderlyingDiagnosticsRuntime` for `isinstance`. Rejected: the runtime protocol check is slower, adds an import that fails on an older `vtherm_api`, and gives the same answer.
2. **Same trigger as before.** `moes_brt100` still listens to the state of the VTherm entity and compares the new value with the last one seen; only the source changes. The event no longer carries the value, so the quirk reads the runtime when the event fires. Alternative: the hook `InterfaceUnderlyingCommandSentHook`. Rejected for this fix: it needs a new registration and a new contract level; the state listener already works and the confirmation re-reads the live value after 30 s.
3. **`tuya_tv02` uses the helper too.** It has the same dead read, hidden by its fallback to the target of VTherm, which can overwrite a wheel turn. Alternative: fix only MOES. Rejected: same root cause, a few lines.
4. **Manifest unchanged.** `vtherm_api>=0.13.1` stays. A core older than 0.14.1 publishes no `underlying_diagnostics`, and the quirk degrades as described in the spec. Raising the minimum could conflict with the pin of VTherm.

## Risks

- VTherm may not write its state after it sends a setpoint, so the listener sees no change. The 30 s check after the hook of a mode change and after the off setpoint still runs. Residual risk, to confirm on the installation of the reporter.
- `FakeRuntime` in the tests must expose `underlying_diagnostics`; the tests pin its shape from `vtherm_api` 0.15.0.
