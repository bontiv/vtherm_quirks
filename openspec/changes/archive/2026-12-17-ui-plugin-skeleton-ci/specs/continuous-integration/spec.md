# Spec Delta

## MODIFIED Requirements

### Requirement: What the CI checks
The CI SHALL run five jobs, each reported as its own check: `hacs` (HACS validation of the integration, the `brands` check ignored), `hassfest` (Home Assistant validation of the integration), `python` (the tests), `ui` (install with the lockfile, type check, tests and build of the UI module) and `package` (build of the UI module and of the release archive, then the check of the archive content).

#### Scenario: Pull request
- **WHEN** a pull request is opened
- **THEN** the checks `hacs`, `hassfest`, `python`, `ui` and `package` are reported on its last commit

#### Scenario: Type error in the module
- **WHEN** a pull request has a TypeScript type error in `ui/`
- **THEN** the check `ui` fails and the check `python` is not affected

#### Scenario: Archive without the module
- **WHEN** the build step of the module is removed from the `package` job
- **THEN** the check `package` fails because the archive lacks `www/vtherm-quirks.js`

## ADDED Requirements

### Requirement: Node version and cache
The jobs that run `npm` SHALL use one Node version, declared once in the workflow and compatible with the `engines` of `ui/package.json`, and SHALL install with `npm ci`, never `npm install`.

#### Scenario: Lockfile out of date
- **WHEN** `package.json` and `package-lock.json` disagree
- **THEN** `npm ci` fails and the job fails
