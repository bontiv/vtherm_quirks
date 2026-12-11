# Tasks

## 1. Changelog and version of main

- [x] 1.1 Create `CHANGELOG.md` with the content of `design.md` (D7), after a last review of each section against `git log --no-merges <previous>..<tag>`; verify it has `## [Unreleased]` first and one non-empty `## [<version>]` section for each of the nine tags (`git tag -l 'v*'`)
- [x] 1.2 Set `"version": "0.3.0-beta1"` in `custom_components/vtherm_quirks/manifest.json` in its own commit; verify `git diff v0.3.0-beta1 -- custom_components/` is empty

## 2. Release scripts

- [x] 2.1 Add `scripts/validate_release_tag.py` (stdlib only): `parse_tag` with the SemVer pattern of the dashboard (no build metadata), comparison with the manifest version, stable tag in the history of `origin/main`, outputs `version`, `prerelease`, `on_main` to `$GITHUB_OUTPUT`, tag read from `RELEASE_TAG`; verify `RELEASE_TAG=v0.3.0-beta1 python scripts/validate_release_tag.py` passes on the commit of 1.2 and `RELEASE_TAG=v0.3.0` fails with both versions
- [x] 2.2 Add `scripts/extract_changelog_notes.py` (stdlib only): `extract_section` as the dashboard one (title `## [<version>]` with an optional date, stop at the next version title or link reference, whole-version match, error on missing or empty section), writes to `NOTES_FILE` when set; verify `RELEASE_TAG=v0.3.0-beta1 NOTES_FILE=/tmp/notes.md python scripts/extract_changelog_notes.py` writes the section and `RELEASE_TAG=v9.9.9` fails
- [x] 2.3 Add `scripts/package_release.sh` from the dashboard script without the frontend check (`custom_components/vtherm_quirks` → `dist/vtherm_quirks.zip`, excludes, `cmp` of the manifest); verify `bash scripts/package_release.sh` builds the archive and `unzip -l dist/vtherm_quirks.zip` has `manifest.json` at its root and no `__pycache__`
- [x] 2.4 Add `tests/scripts/test_release_scripts.py` covering valid and invalid tags (`v0.3.0`, `v0.3.0-beta2`, `v1.0.0-rc.1`; `v1.0`, `v01.2.3`, `v1.0.0+b`, `v0.4.0.alpha1`), pre-release detection, manifest mismatch and missing version, section found, missing, empty, and `0.3.0` not matching `0.3.0-beta1`; apply Black and pylint (180 columns); verify `python -m pytest -q tests/scripts` passes

## 3. Workflows

- [x] 3.1 Rewrite `.github/workflows/ci.yml` per D5 (C1-C11): triggers `push` on `main` and `release/**`, `pull_request`, weekly `schedule`, `workflow_call`; concurrency; `permissions: contents: read`; jobs `hacs`, `hassfest`, `python`; `persist-credentials: false`; `comment: "false"`; `PYTHON_VERSION`; action versions of the dashboard; English comments; verify with `actionlint` (or the CI of the pull request) and that the three checks appear on the pull request
- [x] 3.2 Rewrite `.github/workflows/release.yml` per D4 and D5 (R1-R19): trigger `v*`, jobs `validate`, `ci`, `package`, `publish`, `contents: write` only on `publish`, `concurrency` kept, no manifest edit, no push, no `--draft`, `--generate-notes` after the changelog section, `--clobber` on rerun; verify with `actionlint` and `grep -nE 'git (commit|push|tag)|sed -E|--draft' .github/workflows/release.yml` finds nothing

## 4. Skills and documentation

- [x] 4.1 Keep the OpenSpec skills created by `openspec init --tools claude` (`.claude/skills/openspec-*`, `.agents/skills/`); verify `openspec list --json` resolves the root and the six skills are present in both folders
- [x] 4.2 Write `.claude/skills/release/SKILL.md` per D6, in English, from the dashboard skill; verify every command it gives exists in the repository (scripts of group 2, jobs of group 3) and that it never moves or deletes a tag
- [x] 4.3 Add a "Releasing" section to `CONTRIBUTING.md` (format of the tag, release commit, changelog, `release/<version>` branch, what the workflow checks) pointing to the skill; verify the section matches `release.yml` and the skill

## 5. Integration checks

- [x] 5.1 Run the full test suite (`python -m pytest -q --timeout=60`) and, on the pull request, verify the jobs `hacs`, `hassfest` and `python` pass
- [x] 5.2 Dry-run the release chain locally on the branch: `RELEASE_TAG=v0.3.0-beta1` passes the two scripts, `bash scripts/package_release.sh` succeeds, and a `RELEASE_TAG` that differs from the manifest fails

## Workflow follow-up

- Open a pull request; the user merges it.
- The next release (`0.3.0-beta2` or `0.3.0`) uses the release skill and confirms the whole chain on GitHub (published, pre-release flag, zip, changelog text then generated notes).
- Archive the change after that release, then verify the archived `release-packaging`, `continuous-integration` and `changelog` specs.
- Owner decision, outside the files: tag ruleset and required checks (see design Open Questions).
