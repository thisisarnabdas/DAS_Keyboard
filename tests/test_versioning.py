# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests for the single-step version policy and version file consistency."""

from __future__ import annotations

import importlib.util
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "bump_version.py"


def load_bump_module():
    spec = importlib.util.spec_from_file_location("das_bump_version", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class VersioningTests(unittest.TestCase):
    def test_next_version_sequence(self):
        bump = load_bump_module()
        self.assertEqual(bump.next_version("1.0"), "1.1")
        self.assertEqual(bump.next_version("1.8"), "1.9")
        self.assertEqual(bump.next_version("1.9"), "2.0")
        self.assertEqual(bump.next_version("2.9"), "3.0")
        with self.assertRaises(ValueError):
            bump.next_version("1.10")

    def test_version_files_are_consistent(self):
        bump = load_bump_module()
        version = bump.current_version()
        match = re.match(r"^(\d+)\.([0-9])$", version)
        self.assertIsNotNone(match, version)
        major, minor = match.group(1), match.group(2)
        file_version = f"{major}.{minor}.0.0"
        backend = (ROOT / "das_keyboard" / "backend.py").read_text(encoding="utf-8")
        self.assertIn(f'APP_VERSION = "{version}"', backend)
        setup = (ROOT / "installer" / "setup_app.py").read_text(encoding="utf-8")
        self.assertIn(f'APP_VERSION = "{version}"', setup)
        uninstall = (ROOT / "installer" / "uninstall_ui.py").read_text(encoding="utf-8")
        self.assertIn(f'subtitle="Version {version} Uninstaller"', uninstall)
        for rel in (
            "version_info.txt",
            "installer/setup_version_info.txt",
            "installer/uninstaller_version_info.txt",
        ):
            text = (ROOT / rel).read_text(encoding="utf-8")
            self.assertIn(f'StringStruct("FileVersion", "{file_version}")', text)
            self.assertIn(f'StringStruct("ProductVersion", "{version}")', text)
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn(f"Version {version}.", readme)
        self.assertIn(f'alt="Version {version}"', readme)
        self.assertIn(f"badge/version-{version}-", readme)


if __name__ == "__main__":
    unittest.main()
