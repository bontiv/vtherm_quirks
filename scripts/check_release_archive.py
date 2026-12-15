"""Check the content of the release archive before it is published.

The archive is what HACS installs: the content of ``custom_components/vtherm_quirks/`` at its root, with the built UI module in
``www/``. The module is not committed, so this check is the guard against an archive without it. It looks at the file entries only
(the directory entries that ``zip -r`` adds end with ``/``), and it never changes a file.

Usage: ``python scripts/check_release_archive.py dist/vtherm_quirks.zip``.
"""

from __future__ import annotations

import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

MANIFEST = ROOT / "custom_components" / "vtherm_quirks" / "manifest.json"
MODULE = "www/vtherm-quirks.js"
REQUIRED = ("manifest.json", "__init__.py", MODULE)
# Folders and suffixes that must not be in the archive.
FORBIDDEN_FOLDERS = ("ui", "node_modules", "__pycache__", "tests")
FORBIDDEN_SUFFIXES = (".map", ".pyc")
CHUNK_PATTERN = re.compile(r"""["']\./(chunks/[^"']+)["']""")


def find_problems(archive: zipfile.ZipFile, manifest: bytes) -> list[str]:
    """The problems of an archive, one text each. An empty list means that it is good."""
    names = [name for name in archive.namelist() if not name.endswith("/")]
    present = set(names)
    problems = [f"missing: {path}" for path in REQUIRED if path not in present]
    for name in names:
        parts = name.split("/")
        if any(part in FORBIDDEN_FOLDERS for part in parts[:-1]) or name.endswith(FORBIDDEN_SUFFIXES):
            problems.append(f"unwanted: {name}")
    if "manifest.json" in present and archive.read("manifest.json") != manifest:
        problems.append("manifest.json differs from the one of the repository")
    if MODULE in present:
        text = archive.read(MODULE).decode("utf-8", errors="replace")
        for chunk in sorted(set(CHUNK_PATTERN.findall(text))):
            if f"www/{chunk}" not in present:
                problems.append(f"missing: www/{chunk} (imported by {MODULE})")
    return problems


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: check_release_archive.py <archive.zip>", file=sys.stderr)
        return 2
    with zipfile.ZipFile(argv[1]) as archive:
        problems = find_problems(archive, MANIFEST.read_bytes())
    for problem in problems:
        print(f"::error::{problem}")
    if problems:
        return 1
    print(f"{argv[1]}: the archive is good")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
