---
name: release
description: Publish a version of Versatile Thermostat Quirks. Use when the user asks to release, publish, tag or bump the version (for example "release 0.3.0-beta2", "make a release", "tag the version"), optionally after merging a branch into main. Archives the finished OpenSpec changes, bumps the manifest, writes the section of the changelog, commits on a release branch, waits for its CI, fast-forwards main, tags, pushes, then follows the release workflow to the GitHub Release.
license: MIT
metadata:
  version: "1.0"
---

Publish a version: bump, commit, tag, push, and follow `.github/workflows/release.yml` until the GitHub Release exists.

The reference is the section "Releasing" of [CONTRIBUTING.md](../../../CONTRIBUTING.md). When they differ, the workflow
(`.github/workflows/release.yml`) and `scripts/validate_release_tag.py` are the source.

**Input**: the version, without `v` (for example `0.3.0-beta2` or `0.3.0`), and optionally a branch to merge into `main` first.
If the user gives no version, read the current one in `custom_components/vtherm_quirks/manifest.json`, propose the next one (the next
beta for a beta, else the next patch) and ask before going on.

**Authorization**: the user's request to release authorizes the OpenSpec archive commit, the release commit, the tag and the pushes of
this procedure, for that version only. Anything else (force push of `main`, deleting or moving a tag, deleting a Release) needs its own
confirmation.

## Steps
1. **Archive the OpenSpec changes.** List the active changes: `openspec list` (or `ls openspec/changes`, ignoring `archive`).
   - None: go to step 2.
   - Otherwise keep the ones that can be archived: all their tasks are done (`openspec status --change "<name>"`, or `tasks.md` fully
     checked). Leave the others alone and mention them in the report.
   - For each archivable change, run the skill `openspec-sync-specs` (delta specs into the main specs), then the skill
     `openspec-archive-change`. Do not ask the questions of those skills again when the answer is obvious: sync, then archive.
   - Commit the result: `git add openspec`, then `git commit -m "chore: archive openspec changes"` (no trailers). If nothing was
     archived, there is nothing to commit.

2. **Check the version.** `v<version>` must match the format of the tag: `v<major>.<minor>.<patch>`, an optional pre-release suffix
   (`-beta2`, `-rc.1`), no build metadata (`+...`), no leading zero. PEP 440 forms such as `0.4.0.alpha1` are refused. A version
   without suffix is stable, one with a suffix is a pre-release. Check that the tag does not exist yet:
   `git ls-remote --tags origin "v<version>"` prints nothing.

3. **Start from an up-to-date `main`.**
   - `git fetch origin`, then `git status`: the working tree must be clean. If it is not, stop and ask what to do with the changes.
   - With a branch to merge: `git checkout main`, `git merge --ff-only <branch>` (a fast-forward keeps the commits that the CI tested),
     then `git push origin main`. If the fast-forward is refused, stop and ask: the branch must be rebased first.
   - Without a branch: `git checkout main` and `git merge --ff-only origin/main`.
   - A stable tag must be on the history of `origin/main`. A pre-release tag may be on another branch: release from `main` unless the
     user asks otherwise.

4. **Bump the version, from `<old>` to `<version>`.** Only one file holds it: the `version` of
   `custom_components/vtherm_quirks/manifest.json`. Replace only that line, to keep the formatting.

5. **Write the changelog.** In `CHANGELOG.md`, the content of `## [Unreleased]` becomes the section of the version:
   - Keep an empty `## [Unreleased]` at the top, then `## [<version>]` with one sentence that sums up the version.
   - The parts are, in this order and only when they have content: `### Added`, `### Changed`, `### Fixed`, `### Removed`,
     `### For contributors`.
   - A change of the required `vtherm_api` or Versatile Thermostat version goes under `### Changed`.
   - **A stable version also takes over its pre-releases.** When `<version>` has no suffix, find the last stable release (the highest
     `v<major>.<minor>.<patch>` tag without suffix, `git tag --list 'v*' --sort=-v:refname`), then collect every pre-release section of
     `CHANGELOG.md` above it (`## [0.4.0-beta1]`, `## [0.4.0-rc.1]`, ...: the titles with a suffix, between `## [Unreleased]` and the
     title of that release). Their content goes into the new section, with the content of `## [Unreleased]`:
     - the parts are merged by name, in the order above; the entries keep the order of the sections, the oldest pre-release first;
     - an entry that a later pre-release replaced or undid is written once, in its final form; nothing is dropped otherwise;
     - the sentence that sums up the version covers the whole stable release, not only the last pre-release;
     - the pre-release sections stay in the file as they are: their GitHub Releases were built from them, and the extraction script
       finds a section by its exact title.
     A pre-release takes only `## [Unreleased]`: it never reads the sections of earlier pre-releases.
   - Read `git log --oneline v<previous>..HEAD` and complete the sections with what the commits changed and the changelog lacks, in the
     style of the earlier sections. `v<previous>` is the last stable release for a stable version, and the last tag (stable or
     pre-release) for a pre-release. The changelog is in English.

6. **Check before committing.**
   - `RELEASE_TAG=v<version> python scripts/validate_release_tag.py`: the format and the manifest. Before the merge into `main`, it
     reports a stable tag as not in `main`; that check is final only on the tagged commit.
   - `RELEASE_TAG=v<version> python scripts/extract_changelog_notes.py`: the section exists and is not empty.
   - `cd ui && npm ci && npm run build && cd ..`, then `bash scripts/package_release.sh` and `python scripts/check_release_archive.py dist/vtherm_quirks.zip`, then `unzip -l dist/vtherm_quirks.zip`: `manifest.json` at the root, `www/vtherm-quirks.js`, no `__pycache__`.
   - `python -m pytest -q --timeout=60` (Python 3.14 and `requirements_test.txt`, as the CI).

   Fix anything that fails before going on.

7. **Commit on a release branch and wait for its CI.** The CI runs on every branch `release/**`, so the commit gets its checks there,
   then reaches `main` unchanged by a fast-forward, without a pull request.
   - `git checkout -b release/<version>`, from the up-to-date `main` of step 3.
   - `git add custom_components/vtherm_quirks/manifest.json CHANGELOG.md` (only the files of steps 4 and 5 must be in `git status`),
     then `git commit -m "chore: release <version>"`. The message is exactly that, without trailers.
   - `git push origin release/<version>`.
   - `gh run list --workflow ci.yml --branch release/<version> --limit 1 --json databaseId,status,conclusion,headSha` gives its run
     (it can take a few seconds to appear; `headSha` is `git rev-parse HEAD`), then `gh run watch <id> --exit-status` waits for it.
     It runs in the background when the tool allows it: do not poll in a loop. The jobs `hacs`, `hassfest` and `python` must succeed.
   - If the CI fails: read `gh run view <id> --log-failed`, fix the cause in a new commit on the branch, push it, and wait for its CI
     again. Nothing is on `main` and no tag exists yet.

8. **Merge, tag and push.**
   - `git checkout main`, `git merge --ff-only release/<version>`, then `git push origin main`. If the fast-forward is refused, `main`
     moved: `git fetch origin`, rebase the branch on `origin/main` (`git checkout release/<version>`, `git rebase origin/main`), push it
     with `git push --force-with-lease origin release/<version>` (allowed: only `main` is protected), wait for its CI again, and redo
     this step.
   - `git tag v<version>`: a lightweight tag on that same commit, then `git push origin v<version>`. The tag starts `release.yml`.
   - `git push --delete origin release/<version>`, then `git branch -d release/<version>`.

9. **Follow the release.**
   - `gh run list --workflow release.yml --limit 3` gives the run of the tag (`headBranch` is the tag).
   - `gh run watch <id> --exit-status` waits for it. It runs in the background when the tool allows it: do not poll in a loop.
   - Then `gh run view <id> --json jobs --jq '.jobs[] | "\(.name): \(.conclusion)"'`: `validate`, `ci` (`hacs`, `hassfest`,
     `python`), `package` and `publish` must succeed.
   - `gh release view v<version>`: the Release is published (not a draft), marked pre-release when the version has a suffix, with
     `vtherm_quirks.zip`, and its text starts with the section of the changelog.
   - Report the CI run of step 7 too, and the CI of the push on `main`.

10. **Report**: the commit, the tag, each job, and the link of the Release.

## When it fails
Read the log of the failed job: `gh run view <id> --log-failed`.

A published tag is never deleted or moved: HACS users may already have seen it.

- **A job fails for a reason outside the code** (a network error, a service of GitHub down): rerun it on the same tag,
  `gh run rerun <id> --failed`.
- **`validate`, `ci` or `package` fails because of the code**: nothing was published, but the tag is not reused. Release the next
  version instead:
  - The next version is the next suffix for a pre-release (`0.3.0-beta2` becomes `0.3.0-beta3`, `-rc.1` becomes `-rc.2`), the next
    patch for a stable one (`0.3.0` becomes `0.3.1`). Ask the user to confirm it.
  - Fix the cause in its own commit on a new branch `release/<next>`, from `main`.
  - In `CHANGELOG.md`, rename the section `## [<version>]` to `## [<next>]`: the failed version was never published.
  - Go back to step 4 with `<next>`, on that branch.
- **The archive of the Release must be redone**: rerun the workflow, which replaces the archive of the existing Release and leaves its
  text as it is.
- Never delete a Release without the user's explicit confirmation.

## Guardrails
- The tag and the `version` of the manifest always agree: the workflow refuses the release otherwise.
- Do not change anything else in the release commit. A fix found on the way goes into its own commit, before the release commit.
- Do not tag a commit whose CI is red, and do not force push `main` or a tag. Never delete or move a tag `v*`.
