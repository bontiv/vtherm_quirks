"""Extract the section of a version from CHANGELOG.md, to be the start of the text of its GitHub Release.

GitHub appends its own generated notes (merged pull requests, contributors, comparison link) after this text. The tag comes from the
environment variable ``RELEASE_TAG``, never from the command line, so that it is not interpolated in a shell. The section is written
to the file named by ``NOTES_FILE`` when this variable is set. The script fails when the section is missing or empty, so that a
release without a changelog is refused before anything is built.
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

from validate_release_tag import ROOT, parse_tag  # pylint: disable=import-error  # run as a script from scripts/

# A title of version: "## [0.3.0]", optionally followed by a date such as " - 2026-12-11".
VERSION_TITLE = re.compile(r"^## \[([^\]]+)\](?:\s+-\s+\S.*)?\s*$")

# A link reference at the end of the file: "[0.3.0]: https://...".
LINK_REFERENCE = re.compile(r"^\[[^\]]+\]:\s")


def extract_section(changelog: str, version: str) -> str:
    """Return the section of a version, without its title and the empty lines around it.

    The section ends at the next title of version, at the first link reference, or at the end of the file. The version is compared
    as a whole, so "0.3.0" never matches "0.3.0-beta1". Raise ValueError when the section is missing or empty.
    """
    lines = changelog.splitlines()
    start = next((index for index, line in enumerate(lines) if (match := VERSION_TITLE.match(line)) and match.group(1) == version), None)
    if start is None:
        raise ValueError(f'CHANGELOG.md has no section "## [{version}]". Write the section of the version before the release.')
    end = next((index for index in range(start + 1, len(lines)) if VERSION_TITLE.match(lines[index]) or LINK_REFERENCE.match(lines[index])), len(lines))
    section = "\n".join(lines[start + 1 : end]).strip()
    if not section:
        raise ValueError(f'The section "## [{version}]" of CHANGELOG.md is empty. Write what changed in this version.')
    return section


def main() -> int:
    """Check, and optionally write, the section of the version of RELEASE_TAG, return the exit code."""
    path = ROOT / "CHANGELOG.md"
    try:
        version = parse_tag(os.environ.get("RELEASE_TAG", "")).version
        if not path.is_file():
            raise ValueError("CHANGELOG.md does not exist.")
        section = extract_section(path.read_text(encoding="utf-8"), version)
    except ValueError as error:
        print(error, file=sys.stderr)
        return 1
    notes_file = os.environ.get("NOTES_FILE")
    if notes_file:
        Path(notes_file).write_text(f"{section}\n", encoding="utf-8")
    print(f"The changelog has a section for {version} ({len(section.splitlines())} lines).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
