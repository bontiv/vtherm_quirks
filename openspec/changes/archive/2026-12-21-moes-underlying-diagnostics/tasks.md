# Tasks

## 1. Source of the setpoint

- [x] 1.1 Add `_find_last_sent_temperature(hass, runtime, entity_id)` and `BaseQuirk.last_sent_temperature()` to `quirks/base.py`: diagnostics, then the legacy attribute, then `None` with one warning. Verify with tests: diagnostics win, legacy attribute used, no source (`None`, one warning, not repeated), bad values, other entity, malformed attribute.
- [x] 1.2 Use it in `moes_brt100.py` (`_expected_setpoint`, the listener, `async_start`) and drop its own read of `vtherm_over_climate`. Verify: `tests/quirks/test_moes_brt100.py` publishes the setpoint through the runtime and the existing scenarios pass, plus a test with the legacy attribute only, and a test with no source (nothing confirmed, one warning).
- [x] 1.3 Use it in `tuya_tv02.py` (`_expected_setpoint`), keep the fallback. Verify: a test with the runtime value, one with the legacy attribute, and one with neither.

## 2. Docs and release notes

- [x] 2.1 Update the limit on the setpoint sent by VTherm in `docs/quirks/moes_brt100.md` and `docs/quirks/tuya_tv02.md`, and add a `Fixed` entry under `Unreleased` in `CHANGELOG.md`.

## 3. Checks

- [x] 3.1 Run `pytest` and the linters of the CI; run `openspec validate moes-underlying-diagnostics`.
