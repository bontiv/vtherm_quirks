# Proposal

## Why

Issue #11 asks for a UI plugin that vtherm_dashboard loads. Before any screen exists, the repository needs the whole chain that carries a front-end module to the user: a TypeScript project, a module that registers in the dashboard, the Python side that serves and declares it, a CI that builds and tests it, and a release archive that contains the built module. The built module is not committed, so the CI and the release are the only places where it exists. Doing this first, with an almost empty module, lets the chain be reviewed and proven before the screens (change 3) depend on it.

This is change 2 of 3. Order: `ui-plugin-backend-api`, then `ui-plugin-skeleton-ci` (this one), then `ui-plugin-quirk-forms`. It does not need the websocket commands of change 1 to work; it needs the service entry "Dashboard integration" of change 1 (the plugin is registered when that entry is set up and withdrawn when it is unloaded) and `vtherm_api` 0.13.1, which change 1 sets as the minimum (this change relies on `register_ui_plugin` without a guard).

## What Changes

- New `ui/` project: TypeScript, Vite, `@vtherm/dashboard-sdk` 0.4.0, vitest with happy-dom and the fake dashboard of the SDK, a lockfile, a build that writes `custom_components/vtherm_quirks/www/`.
- A module that defines and registers the UI plugin `vtherm_quirks` (identity, translations, no screen yet).
- Python: serve `www/` under `/vtherm_quirks_static` and declare the plugin with `register_ui_plugin` (`dashboard_version` `>=0.4,<1.0`, URL versioned by the manifest version), only when `vtherm_dashboard` is loaded and the built module exists, at the setup of the service entry; withdraw the declaration when the service entry is unloaded or removed. It exists even when no quirk is configured. Nothing is registered and nothing is logged above debug level otherwise.
- `manifest.json`: `after_dependencies` gains `http` and `vtherm_dashboard`. `dependencies` is unchanged.
- `.gitignore`: `custom_components/vtherm_quirks/www/`, `ui/node_modules/`.
- CI: a job `ui` (install, types, tests, build) and a job `package` (build the archive and check its content).
- Release: the `package` job builds the module before it zips; `scripts/package_release.sh` fails without the module; a new script checks the content of the archive.
- Contributor documentation (build, test, development mode of the dashboard) and a changelog line.

## Capabilities

### New Capabilities
- `dashboard-ui-plugin`: how the integration declares and serves its UI plugin to vtherm_dashboard, its identity, and the cases where it does nothing.
- `ui-module-build`: the `ui/` project, what its build produces and what is committed, and the commands a contributor runs.

### Modified Capabilities
- `continuous-integration`: the CI also builds and tests the UI module and checks the release archive.
- `release-packaging`: the archive contains the built UI module and is checked before it is published; the requirement "Checks before publishing" now names the UI and archive checks.

## Impact

- New: `ui/` (about 8 files), `scripts/check_release_archive.py`, `tests/test_ui_plugin.py`, `tests/scripts/test_check_release_archive.py`.
- Changed: `custom_components/vtherm_quirks/__init__.py` (registration), `const.py`, `manifest.json`, `.gitignore`, `.github/workflows/ci.yml`, `.github/workflows/release.yml`, `scripts/package_release.sh`, `CONTRIBUTING.md` (UI section, Releasing), `.agents/skills/release/SKILL.md` (build step), `CHANGELOG.md`.
- New tooling: Node and npm in CI and for contributors who touch `ui/`. A contributor who only changes Python needs neither.
- Estimated size: about 150 lines of Python, about 250 lines of TypeScript and configuration, about 120 lines of workflow and scripts, about 28 tests (about 13 Python, about 8 vitest, about 7 for the archive check).
