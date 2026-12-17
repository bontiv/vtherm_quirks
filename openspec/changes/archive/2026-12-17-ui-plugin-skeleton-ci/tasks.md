# Tasks

Read `design.md` first. This is change 2 of 3 and needs `vtherm_api` 0.13.1 (change 1, task 1.1). Python tests run in Docker on Windows.

## 1. The `ui/` project

- [x] 1.1 Create `ui/package.json`, `tsconfig.json`, `vite.config.ts`, `vitest.config.ts` and the lockfile (`npm install` once, commit `package-lock.json`). Verify: on a fresh clone `npm ci`, `npm run typecheck`, `npm test` and `npm run build` all pass.
- [x] 1.2 Add `custom_components/vtherm_quirks/www/` and `ui/node_modules/` to `.gitignore`. Verify: after the build `git status --short` lists nothing under `www/`.
- [x] 1.3 Write `src/translations.ts` and `src/main.ts` (identity `vtherm_quirks`, no contribution; fall back as design D5 if the SDK refuses an empty `contributions`). Verify: `www/vtherm-quirks.js` exists after the build and has no `.map` next to it.
- [x] 1.4 Write `test/plugin.test.ts` with the fake dashboard: registration without issue, the id is `vtherm_quirks`, no contribution of the plugin in `thermostat_config`, French and German catalogs complete (`assertCompleteTranslations`). Verify: `npm test` runs about 8 tests and passes.

## 2. Python registration

- [x] 2.1 Add the constants (`UI_PLUGIN_ID`, `STATIC_URL`, `UI_MODULE_NAME`, `DASHBOARD_VERSION`, `WWW_DIR`) to `const.py` and read `MANIFEST_VERSION` once at import. Verify: a test reads the constants and the version of the manifest.
- [x] 2.2 Add `_async_register_ui_plugin`, called by the service branch of `async_setup_entry`, and the withdrawal in the service branch of `async_unload_entry`. Verify in `tests/test_ui_plugin.py`: registered once with the versioned URL and `>=0.4,<1.0`; registered with only the service entry; set up twice registers once; unload of the service withdraws it and the next setup registers it again; setup, unload and removal of a quirk entry leave it as it is.
- [x] 2.3 Cover the no-effect cases. Verify: dashboard absent, `www/` absent, and both absent each register nothing and log nothing at warning level or above (`caplog`); the quirks entry still sets up.
- [x] 2.4 Change `manifest.json` (`after_dependencies`). Verify: a test asserts `dependencies` has no `vtherm_dashboard`; the CI job `hassfest` accepts the manifest.

## 3. CI

- [x] 3.1 Add the job `ui` to `ci.yml`. Verify: opening the pull request shows the check `ui`, and a deliberate type error in a scratch commit turns it red.
- [x] 3.2 Add the job `package` to `ci.yml` (Node, build, `package_release.sh`, archive check). Verify: the check `package` is green, and red when the build step is removed in a scratch commit.

## 4. Release packaging

- [x] 4.1 Make `package_release.sh` fail without `www/vtherm-quirks.js` and drop `*.map` and `node_modules` from the staging folder. Verify: run it on a clone without a build (fails, no zip) and after a build (zip created).
- [x] 4.2 Write `scripts/check_release_archive.py` and `tests/scripts/test_check_release_archive.py`. Verify: about 7 tests (good archive, missing module, `node_modules`, `.map`, manifest differs, missing chunk, directory entries ignored) and the script passes on the real archive. The archive of a clean build holds the 25 tracked files of `custom_components/vtherm_quirks/` plus the built module and its chunks, and the directory entries that `zip -r` adds are not counted.
- [x] 4.3 Add the Node steps and the check to the `package` job of `release.yml`. Verify: read the workflow against the spec; `publish` still `needs: [validate, package]`; run a release with a pre-release tag on a branch and open `unzip -l` of the asset.

## 5. Documentation

- [x] 5.1 Write the section "UI module" and update "Releasing" in `CONTRIBUTING.md` (including line 197, the list of jobs `hacs, hassfest, python`, which becomes `hacs, hassfest, python, ui, package`), and the pre-check in `.agents/skills/release/SKILL.md`. Verify: follow the written steps on a clean clone, including the development entry of the dashboard.
- [x] 5.2 Add the lines under `## [Unreleased]` of `CHANGELOG.md` (`### Added`: the UI module skeleton; `### For contributors`: Node, the build and the archive check). Verify: `python scripts/extract_changelog_notes.py` still passes.
