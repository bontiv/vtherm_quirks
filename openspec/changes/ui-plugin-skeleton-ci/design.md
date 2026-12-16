# Design

Part 2 of 3 of issue #11. Before: `ui-plugin-backend-api` (sets `vtherm_api` 0.13.1, creates the service entry "Dashboard integration" and registers the websocket commands). After: `ui-plugin-quirk-forms` (the screens). This change ships a module that registers and shows nothing.

Labels: **DECISION** (taken by the user; the recommendations of the first draft were all confirmed). There is no open question left.

## Context

Observed:
- `.github/workflows/ci.yml` has three jobs (`hacs`, `hassfest`, `python`) and is called by `release.yml` (`ci`). `release.yml` has `validate`, `ci`, `package` (runs `scripts/package_release.sh`, uploads `dist/vtherm_quirks.zip`) and `publish`. `hacs.json` has `zip_release: true` and `filename: vtherm_quirks.zip`.
- `package_release.sh` copies `custom_components/vtherm_quirks/` to a staging folder, deletes `__pycache__`, `tests`, `.pyc`, `.DS_Store`, checks that the manifest is unchanged, and zips the content at the root.
- `scripts/` holds Python scripts tested in `tests/scripts/` (`validate_release_tag.py`, `extract_changelog_notes.py`). The same style is used for the new archive check.
- `.gitignore` ignores `dist/` and `.worktrees/`.
- Dashboard 0.4.0 (published 2026-12-10): `register_ui_plugin(plugin_id, js_url, dashboard_version, *, requires, load_after, load_before)` exists in `vtherm_api` since 0.11.0; the dashboard requires `vtherm_api>=0.13.1`. The registry is passive: it only checks the shape and the uniqueness of the id; the dashboard decides everything else when the page loads. SDK `@vtherm/dashboard-sdk` 0.4.0 is on npm (`latest`).
- Model plugin `jmcollin78/vtherm_follow_device_changes`: `after_dependencies: ["http", "vtherm_dashboard"]`; `dashboard_available(hass)` reads `hass.config.components`; registers the static path and the plugin in `async_setup` and `async_setup_entry`, guarded by flags in `hass.data`; withdraws the declaration when its last entry unloads; a `ui/` project with Vite library mode, vitest and happy-dom; a workflow `ui.yml`. It **commits** its built bundle (`www/*.js`, 95 KB), has a test that fingerprints it and a CI step that rebuilds and fails on a diff; its release does not run Node.

## Goals / Non-Goals

Goals: the chain source to browser works end to end with an empty module; nothing changes for users without the dashboard or without the module; CI and release produce and check the archive.

Non-goals: contributions, screens, translations of screens (change 3); websocket commands (change 1).

## Decisions

### D1. The built module is not committed (DECISION)
What this changes compared with `vtherm_follow_device_changes`:

| Topic | Committed bundle (the model) | Not committed (here) |
| --- | --- | --- |
| Clone and `custom_components/` copy | the UI works at once | no UI until `npm ci && npm run build` |
| HACS install from a release | works | works, because the archive is built by the release job |
| HACS install of a branch or of `main` (no release asset) | works | no UI, and nothing breaks (D3) |
| Review of a pull request | a 95 KB generated diff | only sources |
| Reproducibility check | CI rebuilds and compares with the commit | the archive check (D6) replaces it |
| Merge conflicts | on the bundle | none |
| Python-only contributors | need nothing | need nothing (D3) |

The cost is that the release workflow now depends on Node and on the npm registry, and that a dashboard user who installs from a branch sees no section. Accepted.

### D2. Layout of `ui/`
```
ui/
  package.json  package-lock.json  tsconfig.json  vite.config.ts  vitest.config.ts
  src/main.ts          defines the elements, then registerUiPlugin(...)
  src/translations.ts  defineTranslations(en, { fr, de })
  test/plugin.test.ts  fake dashboard, load order from Python, translations
```
`vite.config.ts` as in the sample plugin and the model: library mode, one entry `vtherm-quirks` → `vtherm-quirks.js`, ES format, `outDir` `../custom_components/vtherm_quirks/www`, `emptyOutDir`, no source map (so the archive has no `.map`), the SDK bundled (the dashboard page has no import map), dev server on 5173 with `Access-Control-Allow-Origin: *` and `hmr: false`. Lit is used for the elements (as in the sample; the dashboard needs only a tag name). `package.json`: `"type": "module"`, `engines.node` `>=22.12`, scripts `dev`, `build`, `typecheck` (`tsc --noEmit`), `test` (`vitest run`). `@vtherm/dashboard-sdk` at `^0.4.0` and `lit` at `^3.3.3`, as the sample plugin of the dashboard does. For a 0.x version the caret only allows 0.4.x, so it is as strict as `~0.4.0` and matches the sample; the SDK follows the dashboard, and a new minor is a conscious update together with `dashboard_version`. `lit` is a dependency (bundled into the module), and the dev dependencies are `typescript`, `vite`, `vitest`, `happy-dom` and `@types/node`.

### D3. Python registration (DECISION: no hard dependency, nothing without `www/` or the dashboard)
**Where (DECISION).** The UI plugin is tied to the service entry of change 1 (D12), not to the quirk entries and not to `async_setup`. One coroutine `_async_register_ui_plugin(hass)` is called by the service branch of `async_setup_entry`, and only there. There is no "no entry" case any more: with the service entry, the plugin exists even when no quirk is configured. Steps:
1. Return unless `"vtherm_dashboard" in hass.config.components` (read defensively, as the model does).
2. Return unless the module file exists. The check runs in the executor (`hass.async_add_executor_job(Path.is_file)`), once per setup. A missing file gives one `debug` line.
3. Register the static path `/vtherm_quirks_static` → `www/` once (a flag in `hass.data[DOMAIN]`; `cache_headers=False`, as the sample, because the URL carries the version).
4. `api = VThermAPI.get_vtherm_api(hass)`; `api.register_ui_plugin("vtherm_quirks", f"/vtherm_quirks_static/vtherm-quirks.js?v={MANIFEST_VERSION}", ">=0.4,<1.0", requires=["core"], load_after=["core_tpi"])`. No `getattr` guard (DECISION 5: `vtherm_api` 0.13.1). The declaration is unregistered, then registered, so that a reload with a new version replaces it (this changes its position in the order of registration of `vtherm_api`, which is not the load order: the dashboard computes that one from `requires` and `load_after`).
5. Remember it in `hass.data[DOMAIN]` and withdraw it in the service branch of `async_unload_entry` (unload or removal of the service entry). A quirk entry that is set up, unloaded or removed never touches it. Home Assistant has no way to unregister a static path, so it stays served until the next restart; the module is inert unless the dashboard was told about it.

`MANIFEST_VERSION` is read once at import (the file read must not run in the event loop), `"0"` on failure, as the model does.

Manifest: `after_dependencies` becomes `["versatile_thermostat", "http", "vtherm_dashboard"]`; `dependencies` stays `[]`. `after_dependencies` does not install or require anything: it only makes Home Assistant set the dashboard up first when the user has it. The model's CI (hassfest) accepts the same two entries. This integration imports nothing from the dashboard: the only link is the registry of `vtherm_api`.

Why `requires=["core"]` and `load_after=["core_tpi"]`: the contribution of change 3 is placed after `core_tpi.tab.main`, which needs that plugin loaded before this one when it is present. `core_tpi` is a native plugin, so `load_after` (optional) is enough, `requires` only on `core`.

If the dashboard is installed after Home Assistant started, the plugin appears at the next reload or restart of this integration. Documented, as in the model.

### D4. Dashboard version (DECISION)
`dashboard_version = ">=0.4,<1.0"` as a constant in `const.py`. A pre-release `0.4.0-rc.1` is lower than `0.4.0` and is not accepted, which is intended. Each version of the constraint has at least a major and a minor number: the dashboard refuses `<1` (`invalid_constraint`) and does not load the plugin.

### D5. Module of this change
`main.ts` defines no element and no contribution and registers `{ id: "vtherm_quirks", translations, contributions: {} }`. If the SDK refuses an empty `contributions`, the module registers one `thermostat_config` entry behind `visible: () => false`; the task checks it against the fake dashboard first. The element tag names will all start with `vtherm-quirks-`.

### D6. CI and release
`ci.yml`:
- Job `ui`: checkout, `actions/setup-node` (Node 24, from `engines` (`>=24`) of `package.json` of vtherm_dashboard and from its CI; the `engines` of this project allows 22.12 and later), `npm ci --no-audit --no-fund`, `npm run typecheck`, `npm test`, `npm run build`. Cache `npm` with `ui/package-lock.json`. Working directory `ui`. Pin the actions to the same kind of version as the existing steps.
- Job `package`: the same Node and build steps, then `bash scripts/package_release.sh`, then `python scripts/check_release_archive.py dist/vtherm_quirks.zip`. This runs on every pull request, so a broken archive is seen before a release, and `release.yml` gets it through its `ci` job.

**Two builds of the module per release (DECISION: kept).** `release.yml` calls `ci.yml` through its `ci` job, so the job `package` of `ci.yml` runs once as a check; the `package` job of `release.yml` builds again the archive that is published, and runs the same archive check on it. The cost is about one minute of CI. One build would need the CI job to upload an artifact for the release to reuse, which couples the two workflows for little gain, and the check on the published archive is worth having.

`release.yml`: the `package` job gains the Node and `npm ci && npm run build` steps before `package_release.sh`, and the check after it. The `publish` job still needs `package`, so a failing check stops the publication.

`scripts/package_release.sh`: fails with "build the UI module first: cd ui && npm ci && npm run build" when `www/vtherm-quirks.js` is missing; also removes `*.map` and `node_modules` from the staging folder as a safety net.

`scripts/check_release_archive.py <zip>` (Python standard library, `zipfile`): looks at the file entries only and skips the directory entries that `zip -r` adds (names ending with `/`); fails when `manifest.json` or `www/vtherm-quirks.js` or `__init__.py` is missing, when an entry starts with `ui/` or contains `node_modules/`, `__pycache__/`, `tests/`, or ends with `.map` or `.pyc`, when `manifest.json` differs from the one in `custom_components/vtherm_quirks/`, and when a chunk that `vtherm-quirks.js` imports through `./chunks/...` is not in the archive. Unit tests build small zips in a temp folder.

### D7. Node 24 in CI (DECISION)
Node 24 in the workflows and `engines` `>=22.12`. The difference with Node 22 (the model) has no effect on the output.

### D8. Contributor documentation
The section "Releasing" of `CONTRIBUTING.md` (line 197) lists the jobs of the CI as `hacs, hassfest, python`; it becomes `hacs, hassfest, python, ui, package`, and says that the release builds the module and checks the archive. `CONTRIBUTING.md` gets a section "UI module": layout, the three npm commands, "a Python-only change needs no Node", `www/` is ignored and built by the CI and the release, and the development mode of the dashboard: `npm run dev`, then **Configuration > Development** with the identifier `vtherm_quirks` and the URL `http://localhost:5173/src/main.ts`. If `www/` was never built, the entry is not "replaces the installed module" but "declared here", so it must give `dashboard_version` `>=0.4,<1.0` and `requires` `core`; alternatively build once. The Releasing section lists the Node step and the archive check, and `.agents/skills/release/SKILL.md` gets the local pre-check `cd ui && npm ci && npm run build && cd .. && bash scripts/package_release.sh && python scripts/check_release_archive.py dist/vtherm_quirks.zip`.

### D9. Windows
Home Assistant does not run on Windows (`fcntl`), so the Python tests run in Docker there. The TypeScript project runs natively on Windows. The scripts `package_release.sh` is bash (Git Bash or WSL); the archive check is Python and runs anywhere.

## Open questions

None. Settled by the user: no second release file for the module alone (the zip is enough), source maps off (a contributor who debugs uses `npm run dev`), and the first-entry limit of the first draft is gone because of the service entry.

## Risks

- The plugin exists only while the service entry is loaded: a user who deletes it in Home Assistant loses the section at the next page load until the repair of change 1 is fixed.
- The release now depends on the npm registry. A registry outage blocks a release; the tag is then released again with the next version (the repository never moves a tag).
- The archive check is the only guard against a missing module. It runs in the CI of every pull request, so the regression is seen before a tag.
- The SDK range `^0.4.0` must be moved with the dashboard.
- `hacs/action` validates the repository, not the archive; it is not expected to look at `www/`.
