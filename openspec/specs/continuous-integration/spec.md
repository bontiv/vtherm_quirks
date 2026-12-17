# continuous-integration Specification

## Purpose
Check every change of the integration (HACS validation, hassfest, tests) on pull requests, on `main` and on release branches, and let the release reuse exactly the same checks.

## Requirements

### Requirement: When the CI runs
The CI SHALL run on every pull request, on every push to `main` and to a branch `release/**`, once a week on `main`, and when another workflow of the repository calls it.

#### Scenario: Release branch
- **WHEN** a commit is pushed to `release/0.3.0`
- **THEN** the CI runs on that commit

#### Scenario: Other branch
- **WHEN** a commit is pushed to a feature branch without a pull request
- **THEN** the CI does not run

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

### Requirement: One run per reference
A new run on a reference SHALL cancel the run still going on the same reference, except on `main`, whose runs are all kept.

#### Scenario: Two pushes on a pull request
- **WHEN** two commits are pushed to a pull request in a row
- **THEN** the run of the first commit is cancelled

### Requirement: Read-only CI
The CI SHALL only have read access to the repository contents, and SHALL NOT keep the token in the checked-out repository.

#### Scenario: Pull request from a fork
- **WHEN** the CI runs for a pull request
- **THEN** no job can write to the repository

### Requirement: Node version and cache
The jobs that run `npm` SHALL use one Node version, declared once in the workflow and compatible with the `engines` of `ui/package.json`, and SHALL install with `npm ci`, never `npm install`.

#### Scenario: Lockfile out of date
- **WHEN** `package.json` and `package-lock.json` disagree
- **THEN** `npm ci` fails and the job fails
