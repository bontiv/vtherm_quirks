"""Tests of scripts/validate_release_tag.py and scripts/extract_changelog_notes.py."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

# The scripts are not a package: they are imported from scripts/, added to the path above.
# pylint: disable=wrong-import-position,import-error
from extract_changelog_notes import extract_section  # noqa: E402
from validate_release_tag import TagInfo, find_branch_problem, find_manifest_problem, parse_tag  # noqa: E402


@pytest.mark.parametrize(
    ("tag", "version", "prerelease"),
    [
        ("v0.3.0", "0.3.0", False),
        ("v0.3.0-beta2", "0.3.0-beta2", True),
        ("v1.0.0-rc.1", "1.0.0-rc.1", True),
        ("v10.20.30", "10.20.30", False),
    ],
)
def test_parse_valid_tag(tag, version, prerelease):
    """A semantic version with the prefix v is accepted, a suffix makes a pre-release."""
    assert parse_tag(tag) == TagInfo(version=version, prerelease=prerelease)


@pytest.mark.parametrize("tag", ["v1.0", "v01.2.3", "v1.0.0+b", "v0.4.0.alpha1", "0.3.0", "v0.3.0-", "", "v0.3.0-beta1 "])
def test_parse_invalid_tag(tag):
    """Short versions, leading zeros, build metadata, PEP 440 and a missing v are refused."""
    with pytest.raises(ValueError, match="is not valid"):
        parse_tag(tag)


def test_manifest_same_version():
    """The manifest with the version of the tag has no problem."""
    assert find_manifest_problem("0.3.0", '{"domain": "vtherm_quirks", "version": "0.3.0"}') is None


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        ('{"version": "0.2.0"}', "the version is 0.2.0, the tag is 0.3.0"),
        ('{"domain": "vtherm_quirks"}', 'there is no "version" field'),
        ('{"version": ""}', 'there is no "version" field'),
        ("not json", "not a valid JSON object"),
        ("[]", "not a valid JSON object"),
        (None, "does not exist"),
    ],
)
def test_manifest_problems(content, expected):
    """A different, missing or unreadable version is reported."""
    assert expected in find_manifest_problem("0.3.0", content)


def test_branch_problem():
    """A stable tag must be on main, a pre-release can be anywhere."""
    assert "history of main" in find_branch_problem(TagInfo("0.3.0", False), on_main=False)
    assert find_branch_problem(TagInfo("0.3.0", False), on_main=True) is None
    assert find_branch_problem(TagInfo("0.4.0-beta1", True), on_main=False) is None


CHANGELOG = """# Changelog

## [Unreleased]

## [0.3.0] - 2026-12-11
The stable release.

### Fixed
- A fix.

## [0.3.0-beta1]
The beta.

### Added
- A quirk.

## [0.2.0]

[0.3.0]: https://github.com/bontiv/vtherm_quirks/compare/v0.2.0...v0.3.0
"""


def test_extract_section_with_date():
    """The section stops at the next title of version, and the date of the title is allowed."""
    assert extract_section(CHANGELOG, "0.3.0") == "The stable release.\n\n### Fixed\n- A fix."


def test_extract_section_whole_version():
    """0.3.0 does not match 0.3.0-beta1, and the reverse."""
    assert extract_section(CHANGELOG, "0.3.0-beta1") == "The beta.\n\n### Added\n- A quirk."


def test_extract_section_missing():
    """A missing section is refused."""
    with pytest.raises(ValueError, match=r"no section \"## \[0.4.0\]\""):
        extract_section(CHANGELOG, "0.4.0")


def test_extract_section_empty():
    """An empty section is refused, even when only link references follow it."""
    with pytest.raises(ValueError, match="is empty"):
        extract_section(CHANGELOG, "0.2.0")


def test_extract_section_of_the_repository():
    """CHANGELOG.md of the repository has a section for the version of the manifest."""
    root = Path(__file__).resolve().parents[2]
    version = json.loads((root / "custom_components/vtherm_quirks/manifest.json").read_text(encoding="utf-8"))["version"]
    assert extract_section((root / "CHANGELOG.md").read_text(encoding="utf-8"), version)
