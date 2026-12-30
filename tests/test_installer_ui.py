# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests for the PySide6 Material 3 installer and uninstaller windows."""

from __future__ import annotations

import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
INSTALLER = ROOT / "installer"
if str(INSTALLER) not in sys.path:
    sys.path.insert(0, str(INSTALLER))

try:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QPoint, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    from das_keyboard.ui import motion
    from m3_ui import M3MessageDialog
    from setup_ui import SetupWindow
    from uninstall_ui import UninstallWindow

    PYSIDE_ERROR: Exception | None = None
except Exception as exc:  # pragma: no cover
    PYSIDE_ERROR = exc


if PYSIDE_ERROR is not None:

    class InstallerUiUnavailableTests(unittest.TestCase):
        @unittest.skip(f"PySide6 is not available: {PYSIDE_ERROR}")
        def test_installer_ui_requires_venv(self):
            pass

else:

    class InstallerUiTests(unittest.TestCase):
        @classmethod
        def setUpClass(cls):
            cls.app = QApplication.instance() or QApplication([])
            cls.app.setQuitOnLastWindowClosed(False)
            cls.app.setStyle("Fusion")

        def setUp(self):
            self.tmp = tempfile.TemporaryDirectory(prefix="das_setup_ui_")
            self.target = Path(self.tmp.name) / "DAS Keyboard"

        def tearDown(self):
            self.tmp.cleanup()

        def pump(self, seconds: float = 0.08) -> None:
            end = time.monotonic() + seconds
            while time.monotonic() < end:
                self.app.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 5)
                time.sleep(0.003)

        def test_setup_window_flow_and_material_animations(self):
            with mock.patch.object(motion, "animations_enabled", return_value=True):
                window = SetupWindow(target=self.target)
                self.assertEqual((window.width(), window.height()), (600, 520))
                self.assertEqual(window.install_button.text(), "Install")
                self.assertEqual(window.cancel_button.text(), "Cancel")
                self.assertTrue(window.desktop_check.isChecked())
                self.assertTrue(window.launch_check.isChecked())
                self.assertFalse(window.progress.isVisible())
                window.show()
                self.assertEqual(window._enter_anim.duration(), motion.DIALOG_ENTER_DURATION)
                self.assertEqual(
                    window._enter_anim.easingCurve().type(),
                    motion.EASE_STANDARD_DECELERATE.type(),
                )
                self.pump(0.05)
                self.assertLess(window.windowOpacity(), 1.0)
                self.pump(0.3)
                self.assertAlmostEqual(window.windowOpacity(), 1.0, places=3)
                for button in (window.install_button, window.cancel_button):
                    button._animate_hover(1.0)
                    self.pump(0.2)
                    self.assertGreater(button._hover, 0.7)
                    button._animate_hover(0.0)
                    self.pump(0.05)

                window.desktop_check.click()
                self.pump(0.05)
                self.assertFalse(window.desktop_check.isChecked())
                self.assertLess(window.desktop_check._check, 1.0)
                self.pump(0.25)
                self.assertAlmostEqual(window.desktop_check._check, 0.0, places=2)
                self.assertEqual(window.desktop_check._check_anim.duration(), 200)

                def fake_install(target, progress=None):
                    for percent, message in (
                        (12.0, "Preparing..."),
                        (55.0, "Installing files..."),
                        (90.0, "Finishing..."),
                    ):
                        if progress is not None:
                            progress(percent, message)
                        time.sleep(0.01)
                    return {"size_bytes": 1234}

                with mock.patch.object(
                    sys.modules["setup_ui"], "install_files", side_effect=fake_install
                ), mock.patch.object(
                    sys.modules["setup_ui"], "install_fonts", return_value=[]
                ), mock.patch.object(
                    sys.modules["setup_ui"],
                    "locate_fonts_dir",
                    return_value=self.target,
                ), mock.patch.object(
                    sys.modules["setup_ui"],
                    "locate_unicode_fonts_dir",
                    return_value=self.target,
                ), mock.patch.object(
                    sys.modules["setup_ui"], "create_shortcuts"
                ), mock.patch.object(
                    sys.modules["setup_ui"], "register_uninstall"
                ):
                    window.install_button.click()
                    self.pump(0.03)
                    self.assertTrue(window._installing)
                    self.assertEqual(window.install_button.text(), "Installing...")
                    self.assertTrue(window.progress.isVisible())
                    self.pump(0.35)
                    self.assertTrue(window._finished)
                    self.assertEqual(window.install_button.text(), "Finish")
                    self.assertEqual(window.status.text(), "DAS Keyboard is installed.")
                    self.assertAlmostEqual(window.progress._value, 100.0, places=1)
                    self.assertFalse(window.cancel_button.isVisible())
                    window.install_button.click()
                    self.assertEqual(
                        window._exit_anim.duration(), motion.DIALOG_EXIT_DURATION
                    )
                    self.pump(0.3)
                    self.assertFalse(window.isVisible())

        def test_uninstaller_window_flow_and_indeterminate_progress(self):
            with mock.patch.object(motion, "animations_enabled", return_value=True):
                window = UninstallWindow(self.target)
                self.assertEqual(window.uninstall_button.text(), "Uninstall")
                self.assertEqual(window.cancel_button.text(), "Cancel")
                self.assertFalse(window.progress.isVisible())
                window.show()
                self.pump(0.35)
                with mock.patch.object(
                    sys.modules["uninstall_ui"], "uninstall"
                ) as uninstall_mock:
                    window.uninstall_button.click()
                    self.pump(0.03)
                    self.assertTrue(window._uninstalling)
                    self.assertEqual(window.uninstall_button.text(), "Uninstalling...")
                    self.assertTrue(window.progress._indeterminate)
                    self.assertTrue(window.progress.isVisible())
                    self.pump(0.25)
                    uninstall_mock.assert_called_once_with(self.target)
                    self.assertTrue(window._finished)
                    self.assertEqual(window.uninstall_button.text(), "Close")
                    self.assertEqual(
                        window.status.text(), "DAS Keyboard has been removed."
                    )
                    self.assertFalse(window.progress._indeterminate)
                    self.assertAlmostEqual(window.progress._value, 100.0, places=1)
                    window.uninstall_button.click()
                    self.pump(0.3)
                    self.assertFalse(window.isVisible())

        def test_message_dialog_is_material_styled_and_animated(self):
            with mock.patch.object(motion, "animations_enabled", return_value=True):
                parent = SetupWindow(target=self.target)
                parent.show()
                self.pump(0.25)
                dialog = M3MessageDialog(
                    parent, "Installation failed", "Example error message", parent._theme
                )
                dialog.show()
                self.assertEqual(dialog._enter_anim.duration(), motion.DIALOG_ENTER_DURATION)
                self.pump(0.05)
                self.assertLess(dialog.windowOpacity(), 1.0)
                self.pump(0.25)
                self.assertAlmostEqual(dialog.windowOpacity(), 1.0, places=3)
                QTest.mouseClick(
                    dialog.ok_button,
                    Qt.MouseButton.LeftButton,
                    Qt.KeyboardModifier.NoModifier,
                    QPoint(20, 20),
                )
                self.assertEqual(dialog._exit_anim.duration(), motion.DIALOG_EXIT_DURATION)
                self.pump(0.04)
                self.assertTrue(dialog._closing)
                self.pump(0.25)
                self.assertFalse(dialog.isVisible())
                parent.request_close()
                self.pump(0.3)


if __name__ == "__main__":
    unittest.main()
