# Tasks

## 1. Source of the setpoint

- [x] 1.1 Add `last_sent_temperature(runtime, entity_id)` to `quirks/base.py`. Verify with tests: entry found, other entity, no property, `None` value, string value.
- [x] 1.2 Use it in `moes_brt100.py` (`_last_sent`, the listener, `async_start`) and drop the read of `vtherm_over_climate`. Verify: `tests/quirks/test_moes_brt100.py` publishes the setpoint through the runtime and the existing scenarios pass, plus a test without the capability (nothing confirmed, off setpoint still confirmed).
- [x] 1.3 Use it in `tuya_tv02.py` (`_expected_setpoint`), keep the fallback. Verify: a test with the runtime value and one without it.

## 2. Docs and release notes

- [x] 2.1 Update the section on the internal attribute in `docs/quirks/moes_brt100.md` and `docs/quirks/tuya_tv02.md`, and add a `Fixed` entry under `Unreleased` in `CHANGELOG.md`.

## 3. Checks

- [x] 3.1 Run `pytest` and the linters of the CI; run `openspec validate moes-underlying-diagnostics`.
