---
name: release
description: Publish a version of Versatile Thermostat Quirks. Use when the user asks to release, publish, tag or bump the version (for example "release 0.3.0-beta2", "make a release", "tag the version"), optionally after merging a branch into main. Archives the finished OpenSpec changes, bumps the manifest, writes the section of the changelog, commits on a release branch, waits for its CI, fast-forwards main, tags, pushes, then follows the release workflow to the GitHub Release.
license: MIT
metadata:
  version: "1.0"
---

The instructions of this skill are in [`.agents/skills/release/SKILL.md`](../../../.agents/skills/release/SKILL.md). Read that file and follow it. It is the only copy: do not change this one.
