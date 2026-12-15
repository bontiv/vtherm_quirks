"""Tests of scripts/check_release_archive.py."""

import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

# The scripts are not a package: they are imported from scripts/, added to the path above.
# pylint: disable=wrong-import-position,import-error
from check_release_archive import find_problems, main  # noqa: E402

MANIFEST = b'{"domain": "vtherm_quirks", "version": "0.4.0"}'
GOOD = {
    "manifest.json": MANIFEST,
    "__init__.py": b"",
    "www/vtherm-quirks.js": b'import "./chunks/shared-abc.js";',
    "www/chunks/shared-abc.js": b"export {};",
}


def build(tmp_path: Path, files: dict[str, bytes], directories: tuple[str, ...] = ()) -> zipfile.ZipFile:
    path = tmp_path / "archive.zip"
    with zipfile.ZipFile(path, "w") as archive:
        for directory in directories:
            archive.writestr(directory, b"")
        for name, content in files.items():
            archive.writestr(name, content)
    return zipfile.ZipFile(path)


def test_good_archive(tmp_path):
    assert find_problems(build(tmp_path, GOOD), MANIFEST) == []


def test_missing_module(tmp_path):
    files = {k: v for k, v in GOOD.items() if k != "www/vtherm-quirks.js"}
    assert find_problems(build(tmp_path, files), MANIFEST) == ["missing: www/vtherm-quirks.js"]


def test_node_modules_and_source_map(tmp_path):
    files = {**GOOD, "ui/node_modules/x/index.js": b"", "www/vtherm-quirks.js.map": b"{}", "tests/a.py": b""}
    problems = find_problems(build(tmp_path, files), MANIFEST)
    assert "unwanted: ui/node_modules/x/index.js" in problems
    assert "unwanted: www/vtherm-quirks.js.map" in problems
    assert "unwanted: tests/a.py" in problems


def test_manifest_differs(tmp_path):
    files = {**GOOD, "manifest.json": b'{"version": "0.3.0"}'}
    assert find_problems(build(tmp_path, files), MANIFEST) == ["manifest.json differs from the one of the repository"]


def test_missing_chunk(tmp_path):
    files = {k: v for k, v in GOOD.items() if k != "www/chunks/shared-abc.js"}
    assert find_problems(build(tmp_path, files), MANIFEST) == ["missing: www/chunks/shared-abc.js (imported by www/vtherm-quirks.js)"]


def test_directory_entries_are_ignored(tmp_path):
    archive = build(tmp_path, GOOD, directories=("www/", "www/chunks/", "ui/"))
    assert find_problems(archive, MANIFEST) == []


def test_main_exit_codes(tmp_path, capsys):
    build(tmp_path, {k: v for k, v in GOOD.items() if k != "__init__.py"}).close()
    assert main(["check", str(tmp_path / "archive.zip")]) == 1
    assert "missing: __init__.py" in capsys.readouterr().out
    assert main(["check"]) == 2
