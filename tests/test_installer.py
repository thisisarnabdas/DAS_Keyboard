# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests for installer folder replacement and leftover cleanup."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
import winreg
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "installer") not in sys.path:
    sys.path.insert(0, str(ROOT / "installer"))

import setup_app
import uninstall_app


class InstallerFolderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="das_setup_")
        root = Path(self.tmp.name)
        self.payload = root / "payload"
        self.payload.mkdir()
        (self.payload / "DAS Keyboard.exe").write_bytes(b"new-exe")
        (self.payload / "Uninstall.exe").write_bytes(b"new-uninstaller")
        internal = self.payload / "_internal"
        internal.mkdir()
        (internal / "data.txt").write_text("payload data", encoding="utf-8")
        self.target = root / "DAS Keyboard"
        patcher = mock.patch.object(setup_app, "payload_root", return_value=self.payload)
        patcher.start()
        self.addCleanup(patcher.stop)
        patcher = mock.patch.object(setup_app, "stop_running_app")
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        self.tmp.cleanup()

    def test_replaces_leftover_uninstaller_only_folder(self):
        self.target.mkdir()
        (self.target / "Uninstall.exe").write_bytes(b"stale-uninstaller")
        info = setup_app.install_files(self.target)
        self.assertEqual(info["target"], self.target.resolve())
        self.assertEqual((self.target / "DAS Keyboard.exe").read_bytes(), b"new-exe")
        self.assertEqual((self.target / "Uninstall.exe").read_bytes(), b"new-uninstaller")
        self.assertTrue((self.target / setup_app.MARKER).is_file())
        self.assertEqual((self.target / "_internal" / "data.txt").read_text(encoding="utf-8"), "payload data")

    def test_replaces_partial_known_install_folder(self):
        internal = self.target / "_internal"
        internal.mkdir(parents=True)
        (internal / "old.txt").write_text("leftover", encoding="utf-8")
        setup_app.install_files(self.target)
        self.assertFalse((self.target / "_internal" / "old.txt").exists())
        self.assertTrue((self.target / "DAS Keyboard.exe").is_file())

    def test_stops_running_app_before_replacing_existing_install(self):
        self.target.mkdir()
        (self.target / "Uninstall.exe").write_bytes(b"stale-uninstaller")
        with mock.patch.object(setup_app, "stop_running_app") as stop:
            setup_app.install_files(self.target)
            stop.assert_called_once_with(self.target.resolve())

    def test_refuses_to_replace_unrelated_non_empty_folder(self):
        self.target.mkdir()
        personal = self.target / "personal.txt"
        personal.write_text("keep me", encoding="utf-8")
        with self.assertRaises(RuntimeError):
            setup_app.install_files(self.target)
        self.assertTrue(personal.is_file())
        self.assertFalse((self.target / "DAS Keyboard.exe").exists())


class UninstallerAutostartTests(unittest.TestCase):
    def test_stop_running_apps_targets_installed_executable(self):
        target = Path(r"C:\Apps\DAS Keyboard")
        with mock.patch.object(uninstall_app.subprocess, "run") as run:
            uninstall_app.stop_running_apps(target)
        args, kwargs = run.call_args
        self.assertIn("DAS Keyboard.exe", args[0][-1])
        self.assertEqual(kwargs["env"]["DAS_TARGET_DIR"], str(target))

    def test_remove_autostart_clears_run_and_startup_approved(self):
        base = rf"Software\DAS Keyboard Tests\Uninstaller-{os.getpid()}-{id(self)}"
        run_key = base + r"\Run"
        approved_key = base + r"\StartupApprovedRun"
        try:
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, run_key) as key:
                winreg.SetValueEx(key, "DASKeyboard", 0, winreg.REG_SZ, '"C:\\x\\DAS Keyboard.exe"')
                winreg.SetValueEx(key, "DAS Keyboard", 0, winreg.REG_SZ, '"C:\\x\\DAS Keyboard.exe"')
                winreg.SetValueEx(key, "OtherApp", 0, winreg.REG_SZ, '"C:\\x\\other.exe"')
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, approved_key) as key:
                winreg.SetValueEx(key, "DASKeyboard", 0, winreg.REG_BINARY, b"\x03\x00\x00\x00")
                winreg.SetValueEx(key, "OtherApp", 0, winreg.REG_BINARY, b"\x02\x00\x00\x00")
            with mock.patch.object(uninstall_app, "RUN_KEY", run_key), mock.patch.object(
                uninstall_app, "STARTUP_APPROVED_KEY", approved_key
            ):
                uninstall_app.remove_autostart()
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, run_key) as key:
                self.assertEqual(winreg.QueryValueEx(key, "OtherApp")[0], '"C:\\x\\other.exe"')
                with self.assertRaises(OSError):
                    winreg.QueryValueEx(key, "DASKeyboard")
                with self.assertRaises(OSError):
                    winreg.QueryValueEx(key, "DAS Keyboard")
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, approved_key) as key:
                self.assertEqual(winreg.QueryValueEx(key, "OtherApp")[0], b"\x02\x00\x00\x00")
                with self.assertRaises(OSError):
                    winreg.QueryValueEx(key, "DASKeyboard")
        finally:
            for path in (approved_key, run_key, base, r"Software\DAS Keyboard Tests"):
                try:
                    winreg.DeleteKey(winreg.HKEY_CURRENT_USER, path)
                except OSError:
                    pass


if __name__ == "__main__":
    unittest.main()
