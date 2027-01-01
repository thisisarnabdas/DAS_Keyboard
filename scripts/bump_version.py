#!/usr/bin/env python3
"""Advance the DAS Keyboard version by one step for the next release.

Version sequence: 1.0 -> 1.1 -> ... -> 1.9 -> 2.0 -> 2.1 -> ... -> 2.9 -> 3.0.
Several local changes pushed together are one increment, never one bump per
local edit. Documentation-only changes do not need a version bump.
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INIT_FILE = ROOT / "das_keyboard" / "__init__.py"

_VERSION_RE = re.compile(r"^(\d+)\.([0-9])$")


def next_version(version: str) -> str:
    """Return the next version in the fixed single-step release sequence."""

    match = _VERSION_RE.match(version)
    if match is None:
        raise ValueError(
            f"invalid version {version!r}; expected MAJOR.MINOR with MINOR from 0 to 9"
        )
    major, minor = int(match.group(1)), int(match.group(2))
    if minor == 9:
        return f"{major + 1}.0"
    return f"{major}.{minor + 1}"


def current_version() -> str:
    text = INIT_FILE.read_text(encoding="utf-8")
    match = re.search(r'(?m)^__version__ = "([^"]+)"$', text)
    if match is None:
        raise RuntimeError(f"missing __version__ in {INIT_FILE}")
    return match.group(1)


def _replace_one(path: Path, pattern: str, replacement: str) -> None:
    text = path.read_text(encoding="utf-8")
    updated, count = re.subn(pattern, replacement, text, count=1, flags=re.MULTILINE)
    if count != 1:
        raise RuntimeError(f"could not update version in {path}")
    path.write_text(updated, encoding="utf-8")


def set_version(version: str) -> str:
    old = current_version()
    major, minor = version.split(".")
    file_version = f"{major}.{minor}.0.0"
    _replace_one(INIT_FILE, r'^__version__ = "[^"]+"$', f'__version__ = "{version}"')
    _replace_one(
        ROOT / "das_keyboard" / "backend.py",
        r'^APP_VERSION = "[^"]+"$',
        f'APP_VERSION = "{version}"',
    )
    _replace_one(
        ROOT / "installer" / "setup_app.py",
        r'^APP_VERSION = "[^"]+"$',
        f'APP_VERSION = "{version}"',
    )
    _replace_one(
        ROOT / "installer" / "uninstall_ui.py",
        r'subtitle="Version [^"]+ Uninstaller"',
        f'subtitle="Version {version} Uninstaller"',
    )
    for rel in (
        "version_info.txt",
        "installer/setup_version_info.txt",
        "installer/uninstaller_version_info.txt",
    ):
        path = ROOT / rel
        _replace_one(
            path,
            r'StringStruct\("FileVersion", "[^"]+"\)',
            f'StringStruct("FileVersion", "{file_version}")',
        )
        _replace_one(
            path,
            r'StringStruct\("ProductVersion", "[^"]+"\)',
            f'StringStruct("ProductVersion", "{version}")',
        )
    readme = ROOT / "README.md"
    if readme.is_file():
        text = readme.read_text(encoding="utf-8")
        text, badge_count = re.subn(
            r"badge/version-[0-9]+\.[0-9]+-",
            f"badge/version-{version}-",
            text,
            count=1,
        )
        text, line_count = re.subn(
            r"(?m)(\*\*)?Version [0-9]+\.[0-9]+\.(\*\*)?",
            lambda match: (
                f"{match.group(1) or ''}Version {version}.{match.group(2) or ''}"
            ),
            text,
            count=1,
        )
        text, alt_count = re.subn(
            r'alt="Version [0-9]+\.[0-9]+"',
            f'alt="Version {version}"',
            text,
            count=1,
        )
        if badge_count != 1 or line_count != 1 or alt_count != 1:
            raise RuntimeError(f"could not update version in {readme}")
        readme.write_text(text, encoding="utf-8")
    return old


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="print the next version without editing files",
    )
    args = parser.parse_args()
    old = current_version()
    new = next_version(old)
    if args.dry_run:
        print(f"{old} -> {new}")
        return 0
    set_version(new)
    print(f"Updated DAS Keyboard version: {old} -> {new}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
