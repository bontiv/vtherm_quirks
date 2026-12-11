# Design

## Context

See `proposal.md` for the motivation. Current state, read on `origin/main` (`3b6b6e6`) on 2026-12-11:

- `.github/workflows/release.yml`: one `check` job (validates SemVer or PEP 440 tags, ends green with a notice on an invalid tag) and one `release` job with `contents: write` that sets the manifest version with `sed`, commits, force-moves the tag with a lease, pushes the bump to `main` when `main` is on the tagged commit, zips `custom_components/vtherm_quirks/`, writes notes from `git log` since the closest previous tag, and creates or updates a **draft** Release.
- `.github/workflows/ci.yml`: push on `main`, pull requests, weekly schedule; a `validate` job (HACS + hassfest) and a `tests` job (Python 3.14, `requirements_test.txt`, `pytest --timeout=60`). No `workflow_call`, no concurrency, no permissions block, `actions/checkout@v4`, `actions/setup-python@v5`.
- `hacs.json`: `zip_release: true`, `filename: vtherm_quirks.zip`, `homeassistant: 2025.1.0`, `render_readme: true`.
- Repository rules: one ruleset on the default branch (no deletion, no force push). No tag ruleset, no required checks.
- Tags: `v0.1.0.alpha1`, `v0.1.0.alpha2`, `v0.1.0`, `v0.1.1-beta1`, `v0.1.1-beta2`, `v0.1.1`, `v0.2.0-beta1`, `v0.2.0`, `v0.3.0-beta1`, all with a GitHub Release (published by hand from the drafts). Each tag is a bot commit `chore(release): set manifest version to ...`. `v0.2.0-beta1` (`0bbc0d8`) and `v0.3.0-beta1` (`681f752`) are not on `main`.
- `origin/main` and `v0.3.0-beta1` have the same tree except `manifest.json` (`0.2.0` vs `0.3.0-beta1`).
- No Node.js in the repository: the dashboard scripts (`scripts/*.ts`) cannot be reused as is.

Reference: `vtherm_dashboard/.github/workflows/{release.yml,ci.yml}`, `vtherm_dashboard/scripts/{validate-release-tag.ts,extract-changelog-notes.ts,package-release.sh}`, `vtherm_dashboard/.claude/skills/release/SKILL.md`.

## Goals / Non-Goals

**Goals:**
- Same release model as vtherm_dashboard: the repository is the source of the version, the tag only triggers and is checked, the CI runs again on the tag, the Release text comes from the changelog.
- The workflow never writes to the repository.
- Each check that the workflow makes can be run locally before tagging (the skill runs them).

**Non-Goals:**
- No change of the integration code, the archive name or its content.
- No GitHub settings change (rulesets, required checks, tag protection): they are outside the repository; see Open Questions.
- No CodeQL, no coverage, no npm.
- Existing tags and Releases are not changed.

## Decisions

### D1. Scripts in Python (stdlib) and Bash, not TypeScript

The dashboard uses Node scripts because it already has Node. Quirks has only Python. The two checks become `scripts/validate_release_tag.py` (format, manifest version, branch, outputs `version`, `prerelease`, `on_main` to `$GITHUB_OUTPUT`) and `scripts/extract_changelog_notes.py` (section of the version, `NOTES_FILE`), standard library only, reading the tag from `RELEASE_TAG` (never from the command line, to avoid shell interpolation). The archive is built by `scripts/package_release.sh`, a copy of the dashboard script without the frontend check. Same names as the dashboard, in snake_case as the Python files of the repository.
Alternative: inline Bash in the workflow (current style). Refused: it cannot be run locally the same way, and it cannot be tested.

Tests: `tests/scripts/test_release_scripts.py` covers `parse_tag`, the manifest comparison and `extract_section`. These are pure functions, but the autouse fixtures of `tests/conftest.py` start Home Assistant for every test; the tests still pass, only slower. shortcut: the tests pay the Home Assistant fixture, move them out of `tests/` if this becomes slow.

### D2. Tag format: SemVer without build metadata

Same pattern as the dashboard `TAG_PATTERN`. Pre-release = the version has a `-`. PEP 440 forms (`v0.1.0.alpha1`) are refused from now on: Home Assistant accepts both, but one format makes the pre-release detection and the changelog headings trivial, and the dashboard already uses it. Build metadata (`+...`) is refused because it is ignored by version comparison and badly validated by Home Assistant. The two old PEP 440 tags keep their Releases; their changelog sections use their version as written (`0.1.0.alpha1`).

### D3. Version bumped by a commit, checked on the tag

The release commit sets `manifest.json` and writes the changelog section. The `validate` job compares the tag with the manifest on the tagged commit and fails on mismatch. Everything about moving tags, `--force-with-lease`, annotated tags and pushing to `main` is deleted. Only one version file in quirks: `custom_components/vtherm_quirks/manifest.json`.

### D4. Workflow layout

```
validate ──> ci (workflow_call of ci.yml) ──> package ──> publish
```

- `validate`: checkout with `fetch-depth: 0` (to know whether the commit is in `origin/main`), `validate_release_tag.py`, then `extract_changelog_notes.py` without `NOTES_FILE` (fails early on a missing section).
- `ci`: `uses: ./.github/workflows/ci.yml`.
- `package`: `scripts/package_release.sh`, `actions/upload-artifact` of `dist/vtherm_quirks.zip`.
- `publish`: the only job with `contents: write`. If the Release exists: `gh release upload --clobber`. Else: write the section to `$RUNNER_TEMP/release-notes.md`, then `gh release create "$RELEASE_TAG" vtherm_quirks.zip --title "$RELEASE_TAG" --notes-file ... --generate-notes --verify-tag [--prerelease]`. No `--draft`.

### D5. Comparison with vtherm_dashboard, item by item

`release.yml`:

| # | Item | Quirks today | Dashboard | Decision |
|---|------|--------------|-----------|----------|
| R1 | Manifest edit, bump commit, tag move, push to `main` | yes | no | **Align**: removed (requirement 1) |
| R2 | Tag vs manifest | made equal by the bot | fails on mismatch | **Align** (requirement 2) |
| R3 | CI before release | none | `ci` via `workflow_call` | **Align** (requirement 3): HACS, hassfest and the tests |
| R4 | Release notes | `git log` since previous tag | changelog section + `--generate-notes` | **Align** (requirement 4) |
| R5 | Draft | `--draft` | published | **Align** (requirement 5) |
| R6 | Trigger | `v[0-9]+.[0-9]+.[0-9]+*` | `v*` | **Align**: `v*`, the script rejects the rest |
| R7 | Invalid tag | green run with a notice | failed run | **Align**: a pushed `v*` tag that is not a version is a mistake to see |
| R8 | Accepted formats | SemVer + PEP 440 | SemVer, no build metadata | **Align** (D2) |
| R9 | Pre-release detection | regex groups (SemVer / PEP 440) | `-` in the version | **Align**: `-beta1` → pre-release |
| R10 | Stable tag must be on default branch | no | yes (`master`) | **Align**, branch `main` |
| R11 | Changelog section checked before building | n/a | yes | **Align** |
| R12 | Job split, least privilege | 2 jobs, `contents: write` on the job that also builds | 4 jobs (+npm), write only in `publish` | **Align**: `validate`, `ci`, `package`, `publish` |
| R13 | Zip build | inline `zip` in the source folder, then reads the version in the zip | `package-release.sh`: staging copy, excludes `__pycache__`, `*.pyc`, `tests`, `node_modules`, `.DS_Store`, `cmp` of the manifest, written to `dist/` | **Align**: `scripts/package_release.sh` without the frontend check (quirks has no frontend build); `dist/` is already in `.gitignore` |
| R14 | Existing Release on rerun | updates a draft, fails on a published one | replaces the zip only | **Align**: a rerun repairs the archive of a published Release |
| R15 | `--verify-tag`, `--title <tag>` | yes | yes | Already aligned |
| R16 | Actions | `actions/checkout@v4`, `gh` only | `checkout@v7.0.1`, `upload-artifact@v7.0.2`, `download-artifact@v8.0.2` | **Align** on the same versions |
| R17 | `persist-credentials: false` | no (needed to push) | yes | **Align**: nothing pushes any more |
| R18 | `concurrency: release-${{ github.ref }}` | yes | no | **Keep**: two runs of the same tag (push then manual rerun) must not race on `gh release create`; it costs nothing |
| R19 | `defaults.run.shell: bash` | yes | no (bash is the default on Ubuntu runners) | **Drop**, as the dashboard: it changes nothing on `ubuntu-latest` |
| R20 | Node setup, `publish-npm`, `on_master` output for npm | no | yes | **Keep different**: quirks publishes no package. `on_main` is still output by the script for the log |

`ci.yml`:

| # | Item | Quirks today | Dashboard | Decision |
|---|------|--------------|-----------|----------|
| C1 | `workflow_call` | no | yes | **Align** (requirement 3) |
| C2 | Push branches | `main` | `master`, `release/**` | **Align**: `main`, `release/**` (the release skill commits on `release/<version>` and waits for its CI) |
| C3 | Weekly `schedule` | yes | no | **Keep**: catches new HACS or hassfest rules and new Home Assistant / `vtherm_api` releases between commits on a small, rarely changed repository |
| C4 | Concurrency (cancel except default branch) | no | yes | **Align** |
| C5 | `permissions: contents: read` | missing | yes | **Align** |
| C6 | `persist-credentials: false` | no | yes | **Align** |
| C7 | Jobs | `validate` (HACS + hassfest), `tests` | `hacs`, `hassfest`, `python` (+ frontend, checks, sample-plugin) | **Align** the names and the split: `hacs`, `hassfest`, `python`, so that each can be a required check by name. No frontend, checks or sample-plugin job: nothing to build or lint in TypeScript |
| C8 | HACS action `comment: "false"` | no | yes | **Align**: the workflow has no write right to comment |
| C9 | `PYTHON_VERSION` env | inline `3.14` | env `3.14` | **Align** |
| C10 | Action versions | `checkout@v4`, `setup-python@v5` | `checkout@v7.0.1`, `setup-python@v7.1.0` | **Align** |
| C11 | `hacs/action@main`, `home-assistant/actions/hassfest@master` | yes | yes | Already aligned |
| C12 | Push to `master` runs only some jobs | n/a | `checks`, `hassfest`, `hacs` skipped on `master` | **Keep different**: the CI of quirks takes about a minute; every job runs on `main` |
| C13 | Coverage, artifacts, summary | no | yes | **Keep different**: out of scope, a separate change if wanted |
| C14 | `fetch-external.sh` (Versatile Thermostat, HACS sources) | no | yes | **Keep different**: the tests of quirks need only `vtherm_api` from PyPI |
| C15 | pip dependencies file | `requirements_test.txt` | `requirements-dev.txt` | **Keep**: renaming brings nothing |
| C16 | pytest options | `-q --timeout=60` | `-n auto --cov` | **Keep**: no xdist nor coverage in quirks |

Other files:

| # | Item | Quirks today | Dashboard | Decision |
|---|------|--------------|-----------|----------|
| O1 | `hacs.json` `zip_release` / `filename` | `true` / `vtherm_quirks.zip` | `true` / `vtherm_dashboard.zip` | Already aligned |
| O2 | `hacs.json` `homeassistant` | `2025.1.0` | absent | **Keep**: it is the minimum Home Assistant version that HACS shows and checks for quirks |
| O3 | `CHANGELOG.md` | absent | Keep a Changelog | **Align** |
| O4 | Release skill | absent | `.claude/skills/release/SKILL.md` | **Align**, adapted (D6) |
| O5 | OpenSpec skills for Claude | absent | `.claude/skills/openspec-*`, `.agents/skills/` | **Align**: `openspec init --tools claude` (already run while writing this change) |
| O6 | `codeql.yml` | absent | present, required on `master` | **Keep different** for now: out of scope; see Open Questions |
| O7 | `kiro-review.yml` | absent | present | **Keep different**: not part of the release |
| O8 | Default branch | `main` | `master` | **Keep**: renaming a branch is not needed |
| O9 | Rulesets (required checks on `main`, tag protection) | only no deletion / no force push on `main` | required checks on `master`, protected and checked `v*.*` tags | **Keep different** in this change (GitHub settings, not files); see Open Questions |
| O10 | Release documentation | none | `docs/contributing/releasing.md` | **Align** lightly: a "Releasing" section in `CONTRIBUTING.md` |

### D6. Release skill

`.claude/skills/release/SKILL.md`, same steps as the dashboard skill, adapted:
1. Archive the finished OpenSpec changes (same as dashboard).
2. Check the version format (D2) and that the tag does not exist (`git ls-remote --tags origin "v<version>"`).
3. Start from an up-to-date `main` (clean tree, optional `--ff-only` merge of a branch).
4. Bump: only `custom_components/vtherm_quirks/manifest.json`. Check with `git grep -n '"version"' custom_components/vtherm_quirks/manifest.json`.
5. Changelog: `## [Unreleased]` content becomes `## [<version>]`, sections of the `changelog` spec, completed from `git log --oneline v<previous>..HEAD`. No "For plugin authors" section: quirks has no plugin contract; a change of the required `vtherm_api` or Versatile Thermostat version goes under `### Changed`.
6. Local checks: `RELEASE_TAG=v<version> python scripts/validate_release_tag.py`, `RELEASE_TAG=v<version> python scripts/extract_changelog_notes.py`, `bash scripts/package_release.sh`, `python -m pytest -q --timeout=60`. No npm, no frontend build.
7. Commit `chore: release <version>` on `release/<version>`, push, wait for its CI (`gh run watch`).
8. `git checkout main`, `git merge --ff-only release/<version>`, `git push origin main`, lightweight tag, `git push origin v<version>`, delete the release branch.
9. Follow `release.yml`: jobs `validate`, `ci` (`hacs`, `hassfest`, `python`), `package`, `publish`; `gh release view v<version>` shows the zip and the pre-release flag.
10. Report.
"When it fails": same rules as the dashboard (a failed tag is not reused, release the next suffix or patch), minus npm. Quirks has no tag protection today, but the skill still never moves or deletes a tag, for HACS users that already saw it.

### D7. Proposed content of `CHANGELOG.md` (written at apply time)

Built from `git log --no-merges <previous>..<tag>` for each tag, without the `chore(release)` bot commits. Versions as tagged. To be reviewed before writing.

```markdown
# Changelog
All notable changes of Versatile Thermostat Quirks. The format follows [Keep a Changelog](https://keepachangelog.com/) and the
versions follow [Semantic Versioning](https://semver.org/). Versions before 0.1.1 used PEP 440 pre-release names.

## [Unreleased]

### For contributors
- The release workflow no longer changes `manifest.json` or moves the tag: a release commit sets the version and writes the section of
  this changelog, the tag must match the manifest, the CI runs again on the tag, and the Release is published with the section of the
  changelog and the notes generated by GitHub. See the "Releasing" section of `CONTRIBUTING.md`.
- The CI also runs on the branches `release/**`, and its jobs are `hacs`, `hassfest` and `python`.

## [0.3.0-beta1]
The quirks take over the valve writes of Versatile Thermostat, for the slam close of the Sonoff TRVZB.

### Added
- The quirks receive the before-write calls of Versatile Thermostat (valve write and calibration offset).
- Sonoff TRVZB: slam close. Before Versatile Thermostat closes an open valve, the quirk pre-opens it (10 % by default), then closes
  it firmly, so that the motor keeps its calibration.
- Sonoff TRVZB: the valve recalibration drives the TRV through heating and idle, and the closing degree follows each forced opening.

### Changed
- Requires `vtherm_api` 0.10.0 or later, so a Versatile Thermostat release that calls the underlying hooks.

### Fixed
- Sonoff TRV-ZBT: the slam close before OFF runs once, and the temperature source is always restored, even with slow writes.

## [0.2.0]
The stable release of 0.2.0-beta1, without other change.

## [0.2.0-beta1]
A new quirk for Honeywell Evohome zones.

### Added
- Honeywell Evohome (through RAMSES CC): the quirk keeps the regulated temperature sent to the zone at or above a minimum (6 °C by
  default), so that the zone does not switch between `off` and `heat` at the 5 °C frost protection (issue #6).

## [0.1.1]
The stable release of 0.1.1-beta2, without other change.

## [0.1.1-beta2]
A fix for the Sonoff TRVZB.

### Fixed
- Sonoff TRVZB: two instances of the quirk no longer fight over the closing value of the same valve after a reload.

## [0.1.1-beta1]
A fix for the start of Home Assistant.

### Fixed
- The reload of the VTherms that miss a quirk waits for Versatile Thermostat to finish starting.

### For contributors
- `.pylintrc` with 180 columns, as Versatile Thermostat.

## [0.1.0]
The first stable release.

### For contributors
- The tests run with `pytest-homeassistant`.

## [0.1.0.alpha2]
Three new quirks.

### Added
- Quirks for the Sonoff TRVZB, the Tuya TV02 and the Eurotronic SPZB0001.

### Removed
- The unused `strings.json`.

### For contributors
- The quirks share the entity roles, the Tuya preset logic and the common plumbing of `BaseQuirk`.
- The tests follow `vtherm_api` 0.9.0 and Home Assistant 2026.10.

## [0.1.0.alpha1]
The first version: a framework of quirks for Versatile Thermostat, and two quirks.

### Added
- A framework of quirks: registry with automatic discovery, manager, config flow, and Home Assistant repairs that report what prevents
  a quirk from working.
- Sonoff TRV-ZBT: replaces the valve kick blueprint.
- Moes TRV801 / Tuya TRV601.
- Brand icon and logo; README in English, French and German.

### For contributors
- CI (HACS, hassfest, tests) and a release workflow that builds the HACS archive from a version tag.
```

The `[Unreleased]` entry describes this change. Before the next release, the release skill moves it into that version's section.

## Risks / Trade-offs

- [A maintainer pushes a tag without the release commit] → `validate` fails with both versions; the tag is not reused, the skill releases the next suffix.
- [`main` is not on the published code between now and the next release] → Migration step 1 fixes it once.
- [The tag pattern refuses PEP 440] → the release skill and `CONTRIBUTING.md` give the format; old tags are untouched.
- [Without required checks or tag protection on GitHub, a tag can still be pushed on a red commit] → the workflow itself runs the CI before publishing, so a red commit is never published. Protection is an Open Question.
- [The tests of the scripts start Home Assistant] → accepted (D1).
- [`--generate-notes` lists merged pull requests only] → direct commits are covered by the changelog section, which comes first.

## Migration Plan

1. In the pull request of this change, one commit sets `"version": "0.3.0-beta1"` in `manifest.json` on `main`. The tree of `main` then equals the tree of `v0.3.0-beta1` plus the new files, and the next release commit bumps from `0.3.0-beta1` as the new flow expects. Alternative: leave `0.2.0` until the next release commit; refused because `main` would advertise a version older than the latest Release.
2. Merge the pull request (linear, no force push, as the ruleset requires).
3. The first release with the new flow (for example `0.3.0-beta2` or `0.3.0`) follows the release skill and checks the whole chain.
4. Rollback: revert the commit of the workflows; nothing in the repository depends on them.

## Open Questions

- GitHub settings, outside the files of this change, to decide by the owner: add a tag ruleset (no deletion or move of `v*.*`, required checks `hacs`, `hassfest`, `python`) and required checks on `main`, as on the dashboard. The workflow and the skill work without them.
- Add CodeQL as on the dashboard: a separate change if wanted.
