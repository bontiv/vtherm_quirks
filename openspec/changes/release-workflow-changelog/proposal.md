# Proposal

## Why

The release workflow of vtherm_quirks rewrites `custom_components/vtherm_quirks/manifest.json`, moves the pushed tag onto a bot commit, and pushes that commit to `main` only when `main` is exactly on the tagged commit. The result is a history where the published code is not on `main`: tag `v0.3.0-beta1` points to `681f752` (manifest `0.3.0-beta1`), which is not on `origin/main` (`3b6b6e6`, manifest `0.2.0`), and `v0.2.0-beta1` is not on `main` either. Releases are drafts with a raw list of commits, and there is no changelog. vtherm_dashboard already uses a flow where the version is bumped by a reviewed commit, the tag is only checked against it, the CI runs again on the tag, and the Release text comes from `CHANGELOG.md`. Aligning quirks on it gives one release procedure for both repositories.

## What Changes

- Add a `CHANGELOG.md` in the [Keep a Changelog](https://keepachangelog.com/) format, back-filled with one section per existing tag (`0.1.0.alpha1` to `0.3.0-beta1`) from the git log between tags (proposed content in `design.md`, written at apply time).
- **BREAKING (maintainers)**: the release workflow no longer edits `manifest.json`, no longer commits, no longer moves a tag and no longer pushes to `main`. The version is bumped by a release commit before tagging.
- The release workflow fails when the tag, without `v`, differs from the `version` of `manifest.json` on the tagged commit.
- **BREAKING (maintainers)**: the tag must be `v<major>.<minor>.<patch>` with an optional SemVer pre-release suffix (`-beta1`, `-rc.1`) and no build metadata. PEP 440 tags such as `v0.1.0.alpha1` are refused (the existing ones stay). A tag with a suffix is a pre-release. A stable tag must be on the history of `main`. An invalid tag fails the run instead of ending green with a notice.
- The release workflow runs `ci.yml` through `workflow_call` (HACS, hassfest and the tests) before building anything.
- The text of the GitHub Release is the section of the version in `CHANGELOG.md`, followed by the notes that GitHub generates. A missing or empty section fails the run before anything is built.
- The GitHub Release is published directly (not a draft), marked pre-release when the tag has a suffix. A rerun on an existing Release only replaces `vtherm_quirks.zip`.
- The workflow is split like the dashboard one: `validate` → `ci` → `package` → `publish`; only `publish` has `contents: write`.
- CI aligned on the dashboard: push on `main` and `release/**`, `workflow_call`, concurrency, read-only permissions, `persist-credentials: false`, separate `hacs` and `hassfest` jobs, `comment: "false"` for the HACS action, same pinned action versions.
- Add the skill `.claude/skills/release/SKILL.md` (bump, changelog, release branch, CI, fast-forward `main`, tag, follow the run), and the OpenSpec skills for Claude (`.claude/skills/openspec-*`, `.agents/skills/`), as in vtherm_dashboard.
- Bring `main` back in sync with the last published tag: a commit on `main` sets the manifest to `0.3.0-beta1` (see `design.md`, Migration).
- Document the procedure in a "Releasing" section of `CONTRIBUTING.md`.

The full comparison with vtherm_dashboard, item by item (align or keep different, with the reason), is in `design.md`.

## Capabilities

### New Capabilities
- `release-packaging`: how a version tag becomes a GitHub Release with the HACS archive: tag format, version consistency, branch of the tag, checks before publishing, archive content, Release text, pre-release flag, reruns. Same name as the dashboard capability.
- `continuous-integration`: when the CI runs and what it checks (HACS, hassfest, tests), and that the release reuses it. Same name as the dashboard capability.
- `changelog`: the `CHANGELOG.md` file, its format and the rule that each released version has a non-empty section.

### Modified Capabilities

(none: `openspec/specs/` has no main spec yet)

## Impact

- `.github/workflows/release.yml`: rewritten.
- `.github/workflows/ci.yml`: triggers, `workflow_call`, concurrency, permissions, job split, action versions.
- New `scripts/validate_release_tag.py`, `scripts/extract_changelog_notes.py`, `scripts/package_release.sh`, and their tests.
- New `CHANGELOG.md`, `.claude/skills/release/SKILL.md`, `.claude/skills/openspec-*/`, `.agents/skills/`.
- `custom_components/vtherm_quirks/manifest.json`: `version` set to `0.3.0-beta1` on `main` (no code change).
- `CONTRIBUTING.md`: new "Releasing" section.
- `hacs.json`: unchanged.
- No runtime change for users: the archive content and name stay the same.
