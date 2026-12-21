# Tasks

## 1. Repair

- [x] 1.1 In `quirks/sonoff_trvzb.py` `check_configuration`, add `QuirkIssue("sync_device_internal_temp_unneeded")` when `VT_CONF_SYNC_DEVICE_INTERNAL_TEMP` is on. Verify with tests: present with sync on, absent with sync off.
- [x] 1.2 Add the issue strings to `translations/en.json`, `fr.json`, `de.json`. Verify: the translation tests pass.

## 2. Docs and release notes

- [x] 2.1 Rewrite the synchronization paragraph and add a troubleshooting entry in `docs/quirks/sonoff_trvzb.md`; add a `Fixed` entry citing #21 in `CHANGELOG.md`.

## 3. Checks

- [x] 3.1 Run `pytest` and `openspec validate trvzb-device-sync-notice`.
