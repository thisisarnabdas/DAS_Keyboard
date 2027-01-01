# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests for the bundled Sthiti Classic font and per-user font installer."""

from __future__ import annotations

import shutil
import struct
import tempfile
import time
import unittest
import winreg
from pathlib import Path
from unittest import mock

from installer import font_install
from installer.font_install import (
    FONT_FILES,
    UNICODE_FONT_FILES,
    install_fonts,
    locate_fonts_dir,
    locate_unicode_fonts_dir,
    remove_fonts,
)

ROOT = Path(__file__).resolve().parent.parent
FONT_DIR = ROOT / "assets" / "fonts"
UNICODE_FONT_DIR = ROOT / "vendor" / "ansi2unicode" / "ansi2unicode" / "fonts"
FONT_NAMES = tuple(FONT_FILES.values())
UNICODE_FONT_NAMES = tuple(UNICODE_FONT_FILES.values())


def read_name_records(path: Path) -> dict[int, str]:
    data = path.read_bytes()
    tables = struct.unpack_from(">H", data, 4)[0]
    name = None
    for index in range(tables):
        offset = 12 + index * 16
        tag = data[offset : offset + 4]
        if tag == b"name":
            _, table_offset, length = struct.unpack_from(">III", data, offset + 4)
            name = data[table_offset : table_offset + length]
            break
    if name is None:
        raise AssertionError(f"Missing name table in {path.name}")
    _, count, string_offset = struct.unpack_from(">HHH", name, 0)
    records: dict[int, str] = {}
    for index in range(count):
        platform, encoding, language, name_id, length, offset = struct.unpack_from(
            ">HHHHHH", name, 6 + index * 12
        )
        raw = name[string_offset + offset : string_offset + offset + length]
        if platform in (0, 3):
            value = raw.decode("utf-16-be")
        else:
            value = raw.decode("latin1")
        if platform == 3 and language == 0x409:
            records[name_id] = value
    return records


class SthitiFontAssetTests(unittest.TestCase):
    def test_all_four_style_files_exist(self):
        actual = {path.name for path in FONT_DIR.glob("Sthiti*.ttf")}
        self.assertEqual(actual, set(FONT_NAMES))

    def test_font_identity_metadata(self):
        expected_styles = {
            "Sthiti.ttf": "Regular",
            "Sthiti Bold.ttf": "Bold",
            "Sthiti Italic.ttf": "Italic",
            "Sthiti Bold Italic.ttf": "Bold Italic",
        }
        for filename in FONT_NAMES:
            path = FONT_DIR / filename
            records = read_name_records(path)
            self.assertEqual(records[1], "Sthiti", filename)
            self.assertEqual(records[2], expected_styles[filename], filename)
            self.assertEqual(records[4], "Sthiti" if filename == "Sthiti.ttf" else f"Sthiti {expected_styles[filename]}", filename)
            self.assertEqual(records[5], "DAS Keyboard", filename)
            self.assertTrue(records[0].startswith("Copyright Arnab Das"), filename)


class FontInstallerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="das_font_")
        root = Path(self.tmp.name)
        self.source = root / "bundle"
        shutil.copytree(FONT_DIR, self.source)
        self.unicode_source = root / "unicode_bundle"
        self.unicode_source.mkdir()
        for filename in UNICODE_FONT_NAMES:
            shutil.copy2(UNICODE_FONT_DIR / filename, self.unicode_source / filename)
        self.fonts_dir = root / "Windows Fonts"
        self.register_key = (
            rf"Software\DAS Keyboard Tests\Fonts-{int(time.time() * 1000)}"
        )
        patcher = mock.patch.object(font_install.ctypes, "windll", mock.MagicMock())
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        remove_fonts(self.fonts_dir, self.register_key)
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, self.register_key)
        except OSError:
            pass
        self.tmp.cleanup()

    def test_install_registers_and_remove_cleans_up(self):
        installed = install_fonts(
            self.source,
            self.fonts_dir,
            self.register_key,
            unicode_source_dir=self.unicode_source,
        )
        self.assertEqual(len(installed), 8)
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.register_key) as key:
            for font_files in (FONT_FILES, UNICODE_FONT_FILES):
                for display_name, filename in font_files.items():
                    self.assertTrue((self.fonts_dir / filename).is_file())
                    value, kind = winreg.QueryValueEx(key, display_name)
                    self.assertEqual(kind, winreg.REG_SZ)
                    self.assertEqual(value, str(self.fonts_dir / filename))

        remove_fonts(self.fonts_dir, self.register_key)
        for font_files in (FONT_FILES, UNICODE_FONT_FILES):
            for filename in font_files.values():
                self.assertFalse((self.fonts_dir / filename).exists())
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.register_key) as key:
            for display_name in ("Sthiti (TrueType)", "Noto Serif Bengali W94 (TrueType)"):
                with self.assertRaises(OSError):
                    winreg.QueryValueEx(key, display_name)

    def test_reinstall_identical_locked_fonts_skips_overwrite(self):
        installed = install_fonts(self.source, self.fonts_dir, self.register_key)
        with mock.patch.object(
            font_install.shutil,
            "copy2",
            side_effect=PermissionError("[WinError 32] file is in use"),
        ):
            reinstalled = install_fonts(self.source, self.fonts_dir, self.register_key)
        self.assertEqual(reinstalled, installed)
        for path in installed:
            self.assertTrue(path.is_file())

    def test_locked_existing_font_installs_versioned_copy(self):
        self.fonts_dir.mkdir(parents=True)
        for filename in FONT_NAMES:
            (self.fonts_dir / filename).write_bytes(b"old font")
        with mock.patch.object(
            font_install.os,
            "replace",
            side_effect=PermissionError("[WinError 32] file is in use"),
        ):
            installed = install_fonts(self.source, self.fonts_dir, self.register_key)
        self.assertEqual(len(installed), 4)
        for original, installed_path in zip(FONT_NAMES, installed):
            self.assertNotEqual(installed_path.name, original)
            self.assertTrue(installed_path.is_file())
            self.assertEqual(installed_path.read_bytes(), (self.source / original).read_bytes())
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.register_key) as key:
            self.assertEqual(
                winreg.QueryValueEx(key, "Sthiti (TrueType)")[0],
                str(installed[0]),
            )
        remove_fonts(self.fonts_dir, self.register_key)
        for path in installed:
            self.assertFalse(path.exists())

    def test_install_fails_when_bundled_font_is_missing(self):
        (self.source / "Sthiti Bold.ttf").unlink()
        with self.assertRaises(FileNotFoundError):
            install_fonts(self.source, self.fonts_dir, self.register_key)
        self.assertFalse(self.fonts_dir.exists())

    def test_systemwide_install_registers_font_links_and_cleans_up(self):
        link_key = rf"Software\DAS Keyboard Tests\FontLinks-{int(time.time() * 1000)}"
        try:
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, link_key) as key:
                winreg.SetValueEx(
                    key,
                    "Calibri",
                    0,
                    winreg.REG_MULTI_SZ,
                    ["EXISTING.TTF,Existing Font"],
                )
            installed = install_fonts(
                self.source,
                self.fonts_dir,
                self.register_key,
                unicode_source_dir=self.unicode_source,
                systemwide=True,
                hive=winreg.HKEY_CURRENT_USER,
                font_link_key=link_key,
            )
            self.assertEqual(len(installed), 8)
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, link_key) as key:
                calibri, _kind = winreg.QueryValueEx(key, "Calibri")
                aptos, _kind = winreg.QueryValueEx(key, "Aptos")
            self.assertEqual(calibri[0], "NotoSerifBengaliW94-Regular.ttf,Noto Serif Bengali W94")
            self.assertIn("EXISTING.TTF,Existing Font", calibri)
            self.assertEqual(aptos, ["NotoSerifBengaliW94-Regular.ttf,Noto Serif Bengali W94"])

            remove_fonts(
                self.fonts_dir,
                self.register_key,
                systemwide=True,
                hive=winreg.HKEY_CURRENT_USER,
                font_link_key=link_key,
            )
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, link_key) as key:
                calibri, _kind = winreg.QueryValueEx(key, "Calibri")
                self.assertEqual(calibri, ["EXISTING.TTF,Existing Font"])
                with self.assertRaises(OSError):
                    winreg.QueryValueEx(key, "Aptos")
        finally:
            for path in (
                link_key + r"\Calibri",
                link_key,
                r"Software\DAS Keyboard Tests",
            ):
                try:
                    winreg.DeleteKey(winreg.HKEY_CURRENT_USER, path)
                except OSError:
                    pass

    def test_locate_fonts_handles_source_and_frozen_layouts(self):
        direct = self.source.parent / "direct"
        shutil.copytree(self.source, direct / "assets" / "fonts")
        shutil.copytree(
            self.unicode_source, direct / "ansi2unicode" / "fonts"
        )
        self.assertEqual(locate_fonts_dir(direct), direct / "assets" / "fonts")
        self.assertEqual(
            locate_unicode_fonts_dir(direct),
            direct / "ansi2unicode" / "fonts",
        )

        frozen = self.source.parent / "frozen"
        shutil.copytree(self.source, frozen / "_internal" / "assets" / "fonts")
        shutil.copytree(
            self.unicode_source,
            frozen / "_internal" / "ansi2unicode" / "fonts",
        )
        self.assertEqual(
            locate_fonts_dir(frozen), frozen / "_internal" / "assets" / "fonts"
        )
        self.assertEqual(
            locate_unicode_fonts_dir(frozen),
            frozen / "_internal" / "ansi2unicode" / "fonts",
        )

        empty = self.source.parent / "empty"
        empty.mkdir()
        with self.assertRaises(FileNotFoundError):
            locate_fonts_dir(empty)
        with self.assertRaises(FileNotFoundError):
            locate_unicode_fonts_dir(empty)


if __name__ == "__main__":
    unittest.main()
