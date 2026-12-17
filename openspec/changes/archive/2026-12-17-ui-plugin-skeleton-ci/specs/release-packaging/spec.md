# Spec Delta

## MODIFIED Requirements

### Requirement: Archive content
The release SHALL attach `vtherm_quirks.zip`, the name given by `filename` in `hacs.json`. Its root SHALL be the content of `custom_components/vtherm_quirks/`, with the manifest unchanged, without `__pycache__` folders or `.pyc` files, and with the built UI module: `www/vtherm-quirks.js` and the chunks it imports. The archive SHALL NOT contain `ui/`, `node_modules`, source maps or tests.

#### Scenario: Archive installed by HACS
- **WHEN** HACS installs the Release
- **THEN** it extracts `vtherm_quirks.zip` into `custom_components/vtherm_quirks/` and the extracted `manifest.json` has the version of the tag

#### Scenario: Archive has the module
- **WHEN** the archive is listed
- **THEN** `www/vtherm-quirks.js` is in it

#### Scenario: Archive has no development files
- **WHEN** the archive is listed
- **THEN** it holds no `ui/`, no `node_modules`, no `.map` file and no `tests` folder

### Requirement: Checks before publishing
The release SHALL pass every job of the continuous integration (HACS validation, hassfest, tests, build and tests of the UI module, build and check of the archive) on the tagged commit before it builds the archive or creates the Release.

#### Scenario: Failing test on the tag
- **WHEN** a test fails on the tagged commit
- **THEN** no archive and no GitHub Release are created

#### Scenario: Failing UI check on the tag
- **WHEN** the type check or a test of the UI module fails on the tagged commit
- **THEN** no archive and no GitHub Release are created

## ADDED Requirements

### Requirement: The module is built before the archive
The `package` job of the release SHALL install Node, run `npm ci` and `npm run build` in `ui/`, then build the archive. The script that builds the archive SHALL fail, with a message that says to build the module, when `www/vtherm-quirks.js` does not exist.

#### Scenario: Release run
- **WHEN** a release runs
- **THEN** the module is built in the job before the archive is zipped

#### Scenario: Script without build
- **WHEN** the archive script runs on a clone that was not built
- **THEN** it fails and writes no archive

### Requirement: The archive is checked before it is published
The release SHALL check the content of the archive (the files that must be there, the files that must not, and a manifest equal to the one of the repository) before the `publish` job, and SHALL NOT publish when the check fails.

#### Scenario: Missing module
- **WHEN** the archive has no `www/vtherm-quirks.js`
- **THEN** the check fails with the missing path and no Release is created

#### Scenario: Unwanted file
- **WHEN** the archive holds a `node_modules` folder
- **THEN** the check fails with the path and no Release is created

#### Scenario: Directory entries
- **WHEN** the archive lists directory entries such as `www/`
- **THEN** they are not counted as files and do not fail the check

#### Scenario: Good archive
- **WHEN** the archive holds the integration, the manifest unchanged and the module
- **THEN** the check passes and the release goes on
