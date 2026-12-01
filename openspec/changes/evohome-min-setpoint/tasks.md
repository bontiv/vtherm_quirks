# Tasks

## 1. Hook in the manager

- [ ] 1.1 Add `adjust_regulated_temperature` to the feature manager in `manager.py`, forwarding to the quirks that define it and keeping the previous value on error. Verify with a test in `tests/test_manager.py` (chain of two quirks, one raising).
- [ ] 1.2 Document the optional hook in the docstring of `quirks/base.py`. Verify by reading the docstring next to the other hooks.
- [ ] 1.3 Check that `hooks_available()` in `__init__.py` still works with vtherm_api 0.9.0 and ignores the hook when `InterfaceSetpointModifier` is missing. Verify with a test in `tests/test_init.py`.

## 2. Quirk

- [ ] 2.1 Create `quirks/honeywell_evohome.py` with `quirk_id = "honeywell_evohome"`, type `climate`, scope `over_climate`, no entity role. Verify with `tests/test_registry.py` (discovered, compatible with over_climate only).
- [ ] 2.2 Add the option `min_setpoint` (default 6.0, minimum 5.5, step 0.5). Verify in `tests/quirks/test_honeywell_evohome.py`: default value and refusal of 5.0.
- [ ] 2.3 Implement the floor, with no action when VTherm is off. Verify in the same test file: 5 °C becomes 6 °C, 21 °C stays 21 °C, steps 0.1, 0.5 and 1.
- [ ] 2.4 Implement `match_device` for RAMSES CC devices. Verify with a test on a fake device registry entry, and one on another integration.

## 3. Config flow and texts

- [ ] 3.1 Add the translations in `translations/en.json`, `fr.json` and `de.json`. Verify with the existing config flow tests.
- [ ] 3.2 Add `docs/quirks/honeywell_evohome.md` and list the quirk in the three README files. Verify by reading the page against the spec scenarios.

## 4. Validation

- [ ] 4.1 Run `pytest` and make sure the whole suite passes.
- [ ] 4.2 Ask the issue author (mhutchy) to test the quirk on an Evohome zone and report the device registry data. Verify with a comment on issue #6.
