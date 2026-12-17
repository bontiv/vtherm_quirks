# ui-module-build Specification

## Purpose
Define the TypeScript project of the UI module, what its build produces, what stays out of git, and what a contributor runs to build, test and try it.

## Requirements

### Requirement: Built module is not committed
The folder `custom_components/vtherm_quirks/www/` SHALL be ignored by git. No built file SHALL be committed. The sources, the lockfile and the configuration of `ui/` SHALL be committed.

#### Scenario: After a build
- **WHEN** `npm run build` ran in `ui/` and `git status` is read
- **THEN** no file of `www/` is listed

#### Scenario: Fresh clone
- **WHEN** the repository is cloned
- **THEN** `www/` does not exist and the Python tests pass

### Requirement: Reproducible commands
`ui/` SHALL provide the commands `npm run typecheck`, `npm test` and `npm run build`, usable after `npm ci` with the committed lockfile. The SDK SHALL be limited to the 0.4 series (`@vtherm/dashboard-sdk` `^0.4.0`, 0.4.0 or later and before 0.5).

#### Scenario: Clean install
- **WHEN** `npm ci` then the three commands run on a fresh clone
- **THEN** each succeeds

#### Scenario: SDK version
- **WHEN** `package.json` is read
- **THEN** the SDK dependency accepts 0.4.0 and not 0.5

### Requirement: Build output
`npm run build` SHALL write one ES module `vtherm-quirks.js` (and its chunks) into `custom_components/vtherm_quirks/www/`, with the SDK bundled and no source map. It SHALL empty the folder before it writes.

#### Scenario: Output
- **WHEN** the build succeeds
- **THEN** `www/vtherm-quirks.js` exists and importing it registers the plugin

#### Scenario: Stale file
- **WHEN** a file from an earlier build is in `www/`
- **THEN** it is removed by the next build

### Requirement: Tests use the fake dashboard
The tests of the module SHALL register it in the fake dashboard of the SDK, in the load order that Python declares, and SHALL check the registration, the identifiers and the translations (French and German complete or falling back to English).

#### Scenario: Translation check
- **WHEN** the translation test runs
- **THEN** it fails if a French or German key is not in the English catalog

### Requirement: Development mode is documented
`CONTRIBUTING.md` SHALL explain how to try the module without installing it: build once, serve with `npm run dev` on port 5173 with the cross-origin header, and add an entry for `vtherm_quirks` in the development page of the dashboard; and how to declare it there when `www/` was not built.

#### Scenario: Contributor without a build
- **WHEN** a contributor has not built `www/`
- **THEN** the documentation gives the identifier, the `dashboard_version` and the `requires` to declare in the development page
