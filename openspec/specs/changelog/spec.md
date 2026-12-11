# changelog Specification

## Purpose
Give users and maintainers one place, `CHANGELOG.md`, that says what changed in each version of the integration, and that the GitHub Releases reuse.

## Requirements

### Requirement: Keep a Changelog format
`CHANGELOG.md` SHALL follow Keep a Changelog: an `## [Unreleased]` section at the top, then one `## [<version>]` section per released version, newest first, in English.

#### Scenario: Reading the file
- **WHEN** a user opens `CHANGELOG.md`
- **THEN** the first section is `## [Unreleased]` and the next one is the latest released version

### Requirement: Section parts
A version section SHALL start with one sentence that sums up the version, then the parts that have content, in this order: `### Added`, `### Changed`, `### Fixed`, `### Removed`, `### For contributors`.

#### Scenario: Version with only fixes
- **WHEN** a version only fixes bugs
- **THEN** its section has a summary sentence and a `### Fixed` part, and no empty part

### Requirement: One section per released version
Every version tag published as a Release SHALL have a non-empty section with the same version in `CHANGELOG.md`, the version written without `v`.

#### Scenario: Existing tags
- **WHEN** `CHANGELOG.md` is created
- **THEN** it has one section for each existing tag from `v0.1.0.alpha1` to `v0.3.0-beta1`

#### Scenario: New release
- **WHEN** `v0.3.0` is tagged
- **THEN** `CHANGELOG.md` on the tagged commit has a non-empty `## [0.3.0]` section
