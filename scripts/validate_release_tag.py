"""Validate the tag of a release before anything is built or published.

The tag is the decision to publish, and the repository stays the source of the version. So the script checks that the tag is a
semantic version, that it equals the ``version`` of the manifest, and that a stable tag is on the history of ``main``. It never
changes a file.

The tag comes from the environment variable ``RELEASE_TAG``, never from the command line, so that it is not interpolated in a shell.
The results go to ``$GITHUB_OUTPUT`` when it is set: ``version``, ``prerelease`` and ``on_main``.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Semantic Versioning with the prefix "v", without build metadata ("+..."): Home Assistant compares versions without it and
# validates it badly, so the same text must not mean two versions.
TAG_PATTERN = re.compile(r"^v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(-((0|[1-9][0-9]*|[0-9]*[a-zA-Z-][0-9a-zA-Z-]*)(\.(0|[1-9][0-9]*|[0-9]*[a-zA-Z-][0-9a-zA-Z-]*))*))?$")

MANIFEST = "custom_components/vtherm_quirks/manifest.json"

RELEASE_BRANCH = "main"


@dataclass(frozen=True)
class TagInfo:
    """What the validation found out about a valid tag."""

    version: str
    prerelease: bool


def parse_tag(tag: str) -> TagInfo:
    """Check the format of a tag and return its version, raise ValueError when it is not valid."""
    if not TAG_PATTERN.match(tag):
        raise ValueError(f"The tag {tag!r} is not valid. Use v<major>.<minor>.<patch> with a pre-release suffix or none, no build metadata, e.g. v0.3.0-beta2.")
    version = tag[1:]
    return TagInfo(version=version, prerelease="-" in version)


def find_manifest_problem(version: str, content: str | None) -> str | None:
    """Compare the version of the manifest to the version of the tag, return a sentence for the problem or None."""
    if content is None:
        return f"{MANIFEST}: the file does not exist"
    try:
        found = json.loads(content).get("version")
    except (ValueError, AttributeError):
        return f"{MANIFEST}: the file is not a valid JSON object"
    if not isinstance(found, str) or not found:
        return f'{MANIFEST}: there is no "version" field'
    if found != version:
        return f"{MANIFEST}: the version is {found}, the tag is {version}"
    return None


def find_branch_problem(info: TagInfo, on_main: bool) -> str | None:
    """A stable tag must be on the history of main; a pre-release can be anywhere."""
    if not info.prerelease and not on_main:
        return (
            f"The tag v{info.version} is stable, so its commit must be in the history of {RELEASE_BRANCH}, and it is not. "
            f"Merge the commit into {RELEASE_BRANCH}, or use a pre-release tag such as v{info.version}-rc.1."
        )
    return None


def is_on_main() -> bool:
    """Tell whether the commit that is checked out is in the history of origin/main."""
    result = subprocess.run(["git", "merge-base", "--is-ancestor", "HEAD", f"origin/{RELEASE_BRANCH}"], cwd=ROOT, check=False, capture_output=True)
    return result.returncode == 0


def output(name: str, value: str) -> None:
    """Write a value for the next steps of the workflow."""
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a", encoding="utf-8") as file:
            file.write(f"{name}={value}\n")


def main() -> int:
    """Validate the tag of RELEASE_TAG, return the exit code."""
    tag = os.environ.get("RELEASE_TAG", "")
    try:
        info = parse_tag(tag)
    except ValueError as error:
        print(error, file=sys.stderr)
        return 1
    manifest = ROOT / MANIFEST
    content = manifest.read_text(encoding="utf-8") if manifest.is_file() else None
    on_main = is_on_main()
    problems = [problem for problem in (find_manifest_problem(info.version, content), find_branch_problem(info, on_main)) if problem]
    if problems:
        print(f"The release {tag} is refused:\n" + "\n".join(f"- {problem}" for problem in problems), file=sys.stderr)
        return 1
    output("version", info.version)
    output("prerelease", str(info.prerelease).lower())
    output("on_main", str(on_main).lower())
    kind = "pre-release" if info.prerelease else "stable"
    where = "in" if on_main else "not in"
    print(f"The release {tag} is valid ({kind}, {where} the history of {RELEASE_BRANCH}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
