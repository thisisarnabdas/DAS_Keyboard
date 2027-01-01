# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests for the PySide6 DAS Keyboard redesign, settings and tools."""

from __future__ import annotations

import json
import os
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock

try:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QAbstractAnimation, QEasingCurve, QPoint, Qt
    from PySide6.QtGui import QGuiApplication, QPalette
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QMessageBox, QSystemTrayIcon

    from das_keyboard import autostart
    from das_keyboard.app import DASKeyboardApp
    from das_keyboard.backend import Settings, load_settings, save_settings
    from das_keyboard.main import run_self_test
    from das_keyboard.ui import converter as tools_module
    from das_keyboard.modes import MODE_MENU_LABELS, MODE_TOOLTIPS
    from das_keyboard.theme import classic_font, get_theme, make_tray_icon
    from das_keyboard.ui import motion
    from das_keyboard.ui.buttons import TitleIcon
    from das_keyboard.ui.controls import M3Switch

    PYSIDE_ERROR: Exception | None = None
except Exception as exc:  # pragma: no cover
    PYSIDE_ERROR = exc


if PYSIDE_ERROR is not None:

    class PySide6UnavailableTests(unittest.TestCase):
        @unittest.skip(f"PySide6 is not available: {PYSIDE_ERROR}")
        def test_pyside6_tests_need_venv(self):
            pass

else:

    class SettingsFileTests(unittest.TestCase):
        def setUp(self):
            self.tmp = tempfile.TemporaryDirectory(prefix="das_settings_")
            self.path = Path(self.tmp.name) / "nested" / "settings.json"

        def tearDown(self):
            self.tmp.cleanup()

        def test_defaults(self):
            self.assertEqual(
                load_settings(self.path),
                Settings(),
            )
            defaults = Settings()
            self.assertEqual(defaults.mode, "english")
            self.assertTrue(defaults.always_on_top)
            self.assertEqual(
                (
                    defaults.hotkey_classic,
                    defaults.hotkey_unicode,
                    defaults.hotkey_english,
                    defaults.hotkey_voice,
                    defaults.hotkey_converter,
                    defaults.hotkey_viewer,
                    defaults.hotkey_settings,
                ),
                ("1", "2", "3", "WIN", "4", "5", "6"),
            )
            self.assertEqual(defaults.appearance, "dark")

        def test_roundtrip(self):
            original = Settings(
                mode="unicode",
                always_on_top=False,
                hotkey_classic="7",
                hotkey_unicode="8",
                hotkey_english="9",
                hotkey_voice="G",
                hotkey_converter="0",
                hotkey_viewer="4",
                hotkey_settings="5",
                appearance="light",
                pill_x=-100,
                pill_y=50,
                docx_choice="docx",
            )
            save_settings(self.path, original)
            self.assertEqual(load_settings(self.path), original)

        def test_invalid_json_and_bad_values(self):
            self.path.parent.mkdir(parents=True)
            self.path.write_text("{broken", encoding="utf-8")
            self.assertEqual(load_settings(self.path), Settings())

            self.path.write_text(
                json.dumps(
                    {
                        "mode": "bogus",
                        "always_on_top": "yes",
                        "hotkey_classic": "BB",
                        "hotkey_unicode": "12",
                        "hotkey_english": "q",
                        "hotkey_voice": "C",
                        "hotkey_converter": "x",
                        "hotkey_viewer": "15",
                        "hotkey_settings": "?",
                        "pill_x": True,
                        "pill_y": 2.5,
                        "docx_choice": "bogus",
                    }
                ),
                encoding="utf-8",
            )
            loaded = load_settings(self.path)
            self.assertEqual(loaded.mode, "english")
            self.assertTrue(loaded.always_on_top)
            self.assertEqual(loaded.hotkey_classic, "1")
            self.assertEqual(loaded.hotkey_unicode, "2")
            self.assertEqual(loaded.hotkey_english, "3")
            self.assertEqual(loaded.hotkey_voice, "WIN")
            self.assertEqual(loaded.hotkey_converter, "4")
            self.assertEqual(loaded.hotkey_viewer, "5")
            self.assertEqual(loaded.hotkey_settings, "6")
            self.assertIsNone(loaded.pill_x)
            self.assertIsNone(loaded.pill_y)
            self.assertEqual(loaded.docx_choice, "")

        def test_legacy_theme_migrates_to_appearance(self):
            self.path.parent.mkdir(parents=True)
            self.path.write_text(json.dumps({"theme": "light"}), encoding="utf-8")
            self.assertEqual(load_settings(self.path).appearance, "light")

        def test_old_version_settings_migrate(self):
            self.path.parent.mkdir(parents=True)
            self.path.write_text(
                json.dumps(
                    {
                        "layout": "classic",
                        "start_in_bangla": True,
                        "show_notifications": True,
                        "pill_opacity": 0.7,
                        "pill_x": 10,
                        "pill_y": 20,
                    }
                ),
                encoding="utf-8",
            )
            loaded = load_settings(self.path)
            self.assertEqual(loaded.mode, "classic")
            self.assertEqual((loaded.pill_x, loaded.pill_y), (10, 20))
            self.assertTrue(loaded.always_on_top)


    class DesignWidgetTests(unittest.TestCase):
        @classmethod
        def setUpClass(cls):
            cls.app = QApplication.instance() or QApplication([])
            cls.app.setQuitOnLastWindowClosed(False)
            cls.app.setStyle("Fusion")
            # Keep animation duration assertions deterministic on CI runners
            # where Windows client-area animations may be disabled.
            animations = mock.patch.object(
                motion, "animations_enabled", return_value=True
            )
            animations.start()
            cls._animations_patch = animations

        @classmethod
        def tearDownClass(cls):
            cls._animations_patch.stop()

        def setUp(self):
            self.tmp = tempfile.TemporaryDirectory(prefix="das_ui_")
            self.settings_path = Path(self.tmp.name) / "settings.json"
            self.controllers = []

        def tearDown(self):
            for controller in self.controllers:
                controller.shutdown()
            self.pump(0.03)
            self.tmp.cleanup()

        def pump(self, seconds: float = 0.08) -> None:
            end = time.monotonic() + seconds
            while time.monotonic() < end:
                self.app.processEvents()
                time.sleep(0.003)

        def make_controller(self, **settings) -> DASKeyboardApp:
            if settings:
                save_settings(self.settings_path, Settings(**settings))
            controller = DASKeyboardApp(
                self.app, settings_path=self.settings_path, enable_tray=False
            )
            self.controllers.append(controller)
            self.pump(0.1)
            return controller

        # Pill and modes
        def test_pill_is_small_topmost_nonfocusable_with_all_controls(self):
            controller = self.make_controller()
            pill = controller.pill
            flags = pill.windowFlags()
            self.assertEqual((pill.width(), pill.height()), (430, 70))
            self.assertFalse(hasattr(pill, "hint"))
            self.assertFalse(hasattr(pill, "_hint_for_mode"))
            self.assertTrue(flags & Qt.WindowType.FramelessWindowHint)
            self.assertTrue(flags & Qt.WindowType.WindowStaysOnTopHint)
            self.assertTrue(flags & Qt.WindowType.Tool)
            self.assertTrue(flags & Qt.WindowType.WindowDoesNotAcceptFocus)
            self.assertTrue(pill.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating))
            self.assertEqual(pill.focusPolicy(), Qt.FocusPolicy.NoFocus)
            self.assertEqual(pill.mode(), "english")
            self.assertFalse(hasattr(pill.badge, "_timer"))
            self.assertFalse(hasattr(pill.badge, "_phase"))
            self.assertFalse(hasattr(pill, "set_content_opacity"))
            for button in (
                pill.voice_button,
                pill.converter_button,
                pill.keyboard_button,
                pill.settings_button,
                pill.tray_button,
                pill.close_button,
            ):
                self.assertTrue(button.isVisible())
            self.assertIsNone(controller.tray)

        def test_mode_badge_is_uniform_width_and_shifted_right(self):
            controller = self.make_controller()
            pill = controller.pill
            badge = pill.badge
            self.assertEqual(badge.WIDTH, 128)
            self.assertEqual(pill.BADGE_X, pill.MARGIN_X + 43)
            self.assertEqual((badge.x(), badge.width()), (pill.BADGE_X, badge.WIDTH))
            self.assertLessEqual(badge.x() + badge.width(), pill.voice_button.x())
            for mode in ("classic", "unicode", "english"):
                controller.set_mode(mode)
                self.pump(0.02)
                self.assertEqual((badge.x(), badge.width()), (pill.BADGE_X, badge.WIDTH))
                self.assertLessEqual(
                    badge.x() + badge.width(), pill.voice_button.x()
                )

        def test_pill_empty_area_click_does_not_open_menu(self):
            controller = self.make_controller()
            pill = controller.pill
            menu_requests: list[bool] = []
            pill.menu_requested.connect(lambda: menu_requests.append(True))
            point = None
            for x in range(pill.CONTENT_X + 2, pill.CONTENT_X + pill.PILL_W - 2):
                candidate = QPoint(x, pill.CONTENT_Y + pill.PILL_H // 2)
                if pill.childAt(candidate) is None:
                    point = candidate
                    break
            self.assertIsNotNone(point)
            QTest.mouseClick(
                pill,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                point,
            )
            self.pump(0.05)
            self.assertEqual(menu_requests, [])
            self.assertFalse(controller.popup.isVisible())
            QTest.mouseClick(
                pill,
                Qt.MouseButton.RightButton,
                Qt.KeyboardModifier.NoModifier,
                point,
            )
            self.pump(0.05)
            self.assertEqual(menu_requests, [])
            self.assertFalse(controller.popup.isVisible())

        def test_voice_typing_button_states_and_events(self):
            controller = self.make_controller()
            pill = controller.pill
            button = pill.voice_button
            self.assertEqual(button._hover_anim.duration(), motion.HOVER_DURATION)
            self.assertEqual(
                button._hover_anim.easingCurve().type(),
                QEasingCurve.Type.BezierSpline,
            )
            self.assertEqual(button._icon_name, "mic")
            self.assertEqual(button.toolTip(), "Start Voice Typing (Bengali)")
            self.assertFalse(button._tonal)
            self.assertGreaterEqual(button.x(), pill.badge.x() + pill.badge.width())
            self.assertLess(button.geometry().right(), pill.converter_button.x())

            with mock.patch.object(controller.voice, "start", return_value=True) as start:
                button.clicked.emit()
                start.assert_called_once()
            self.assertEqual(controller._voice_state, "recording")
            self.assertEqual(button._icon_name, "stop")
            self.assertEqual(button.toolTip(), "Stop Voice Typing")
            self.assertTrue(button._tonal)

            with mock.patch.object(
                controller.voice, "stop", return_value=True
            ) as stop, mock.patch.object(controller.hook, "type_text") as type_text:
                button.clicked.emit()
                stop.assert_called_once()
                self.assertEqual(controller._voice_state, "transcribing")
                self.assertEqual(button._icon_name, "hourglass")
                self.assertTrue(button._tonal)
                controller.voice.events.put(("text", " আমি বাংলায় গান গাই "))
                controller.voice.events.put(("state", "idle"))
                self.pump(0.08)
                type_text.assert_called_once_with("আমি বাংলায় গান গাই")
            self.assertEqual(controller._voice_state, "idle")
            self.assertEqual(button._icon_name, "mic")
            self.assertFalse(button._tonal)

            controller.voice.events.put(("error", "No speech was recognized."))
            controller.voice.events.put(("state", "idle"))
            self.pump(0.08)
            self.assertEqual(controller.last_voice_error, "No speech was recognized.")

        def test_mode_switching_does_not_reapply_window_icon(self):
            controller = self.make_controller()
            with mock.patch.object(controller.app, "setWindowIcon") as set_icon:
                for mode in ("classic", "unicode", "english", "classic"):
                    controller.set_mode(mode)
                    self.pump(0.02)
                set_icon.assert_not_called()

        def test_theme_update_uses_palette_without_reapplying_combo_stylesheet(self):
            controller = self.make_controller()
            controller.show_settings()
            self.pump(0.1)
            settings = controller.settings_window
            light = get_theme("light")
            row = settings.classic_row
            with mock.patch.object(row.combo, "setStyleSheet") as set_sheet:
                row.set_theme(light)
                set_sheet.assert_not_called()
            self.assertEqual(
                row.combo.view().palette().color(QPalette.ColorRole.Base),
                light.surface_container,
            )
            self.assertEqual(
                row.label.palette().color(QPalette.ColorRole.WindowText),
                light.on_surface,
            )
            self.assertEqual(
                row.prefix.palette().color(QPalette.ColorRole.WindowText),
                light.on_surface_variant,
            )

        def test_mode_switching_updates_pill_and_persists(self):
            controller = self.make_controller()
            pill = controller.pill
            self.assertEqual(controller.hook.mode, "english")
            self.assertIsNone(controller.hook.engine)

            controller.set_mode("classic")
            self.pump(0.06)
            self.assertEqual(controller.hook.mode, "classic")
            self.assertEqual(pill.mode(), "classic")
            self.assertEqual(pill.badge.mode(), "classic")
            self.assertEqual(pill.height(), 70)
            self.assertTrue(controller.popup.mode_rows["classic"]._active)
            self.assertEqual(controller.settings.mode, "classic")

            controller.set_mode("unicode")
            self.pump(0.06)
            self.assertEqual(pill.badge.mode(), "unicode")

            controller.set_mode("english")
            self.pump(0.06)
            self.assertIsNone(controller.hook.engine)
            self.assertEqual(pill.height(), 70)

            controller._flush_save()
            self.assertEqual(load_settings(self.settings_path).mode, "english")

        def test_initial_state_comes_from_saved_settings(self):
            controller = self.make_controller(
                mode="unicode", appearance="light", pill_x=200, pill_y=150
            )
            self.assertEqual(controller.hook.mode, "unicode")
            self.assertEqual(controller.pill.mode(), "unicode")
            self.assertEqual(controller.theme.key, "light")
            self.assertEqual((controller.pill.x(), controller.pill.y()), (200, 150))

        def test_badge_click_opens_mode_popup_and_row_click_switches_mode(self):
            controller = self.make_controller()
            pill, popup = controller.pill, controller.popup
            QTest.mouseClick(
                pill.badge,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                QPoint(30, 15),
            )
            self.pump(0.2)
            self.assertTrue(popup.isVisible())
            self.assertTrue(popup.mode_rows["english"]._active)

            QTest.mouseClick(
                popup.mode_rows["unicode"],
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                QPoint(80, 16),
            )
            self.pump(0.15)
            self.assertEqual(controller.hook.mode, "unicode")
            self.assertFalse(popup.isVisible())

        def test_switch_follows_m3_measurements(self):
            controller = self.make_controller()
            controller.show_settings()
            self.pump(0.1)
            switch = controller.settings_window.startup_switch
            switch.blockSignals(True)
            switch.setChecked(True)
            switch.blockSignals(False)
            self.assertEqual((switch.width(), switch.height()), (64, 48))
            self.assertEqual(
                (switch.TRACK_W, switch.TRACK_H, switch.TRACK_OUTLINE_W),
                (52, 32, 2),
            )
            self.assertEqual(
                (switch.HANDLE_OFF, switch.HANDLE_ON, switch.HANDLE_PRESSED),
                (16, 24, 28),
            )
            self.assertEqual((switch.ICON_SIZE, switch.STATE_LAYER), (16, 40))
            self.assertEqual(switch.track_rect().size().toTuple(), (52.0, 32.0))
            self.assertTrue(switch.isChecked())
            self.assertEqual(switch.handle_size(), 24)
            switch.setChecked(False)
            self.assertEqual(switch.handle_size(), 16)
            self.assertAlmostEqual(switch.handle_center().x(), switch.track_rect().left() + 16.0)
            switch.setChecked(True)
            self.assertAlmostEqual(switch.handle_center().x(), switch.track_rect().left() + 36.0)

        def test_popup_has_no_always_on_top_switch(self):
            controller = self.make_controller()
            popup = controller.popup
            self.assertFalse(hasattr(popup, "top_switch"))
            self.assertFalse(hasattr(popup, "always_on_top_changed"))
            self.assertEqual((popup.PANEL_W, popup.RADIUS), (280, 4))
            self.assertEqual(popup.mode_rows["english"].height(), 48)
            self.assertEqual(popup.viewer_row.height(), 48)
            controller.show_mode_popup()
            self.pump(0.2)
            self.assertTrue(popup.isVisible())

        def test_popup_menu_is_attached_below_pill(self):
            controller = self.make_controller()
            pill, popup = controller.pill, controller.popup
            controller.show_mode_popup()
            self.pump(0.25)
            self.assertTrue(popup.isVisible())
            self.assertEqual(
                popup.y() + popup.MARGIN,
                pill.y() + pill.CONTENT_Y + pill.PILL_H + 4,
            )
            self.assertEqual(popup.x() + popup.MARGIN, pill.x() + pill.BADGE_X)

        def test_mode_chip_animates_on_layout_switch(self):
            controller = self.make_controller()
            badge = controller.pill.badge
            self.assertEqual(badge._mode_anim.duration(), motion.SELECTION_DURATION)
            self.assertEqual(
                badge._mode_anim.easingCurve().type(),
                QEasingCurve.Type.BezierSpline,
            )
            self.assertFalse(hasattr(badge, "_scale_anim"))
            controller.set_mode("classic")
            self.pump(0.06)
            self.assertGreater(badge._mode_mix, 0.0)
            self.assertLess(badge._mode_mix, 1.0)
            self.pump(0.3)
            self.assertAlmostEqual(badge._mode_mix, 1.0, places=2)

        def test_motion_tokens_match_material_baseline(self):
            self.assertEqual(
                (
                    motion.DURATION_SHORT2,
                    motion.DURATION_SHORT3,
                    motion.DURATION_SHORT4,
                    motion.DURATION_MEDIUM1,
                ),
                (100, 150, 200, 250),
            )
            self.assertEqual(
                (
                    motion.HOVER_DURATION,
                    motion.MENU_OPEN_DURATION,
                    motion.MENU_CLOSE_DURATION,
                    motion.SELECTION_DURATION,
                    motion.DIALOG_ENTER_DURATION,
                    motion.DIALOG_EXIT_DURATION,
                    motion.THEME_DURATION,
                    motion.REDUCED_FADE_DURATION,
                ),
                (150, 150, 100, 200, 200, 150, 250, 100),
            )
            expected = (
                (motion.EASE_STANDARD, (0.607221, 0.877845, 0.975481)),
                (motion.EASE_STANDARD_DECELERATE, (0.690569, 0.889894, 0.976445)),
                (motion.EASE_STANDARD_ACCELERATE, (0.128624, 0.371951, 0.667453)),
            )
            for curve, values in expected:
                self.assertEqual(curve.type(), QEasingCurve.Type.BezierSpline)
                for progress, value in zip((0.25, 0.5, 0.75), values):
                    self.assertAlmostEqual(
                        curve.valueForProgress(progress), value, places=4
                    )
                self.assertAlmostEqual(curve.valueForProgress(1.0), 1.0, places=5)

        def test_popup_menu_has_symmetric_slide_transition(self):
            controller = self.make_controller()
            popup = controller.popup
            controller.show_mode_popup()
            self.assertTrue(popup.isVisible())
            self.assertEqual(popup._open_anim.duration(), motion.MENU_OPEN_DURATION)
            self.assertEqual(
                popup._open_anim.easingCurve().type(),
                QEasingCurve.Type.BezierSpline,
            )
            self.assertEqual(popup.y(), popup._final_pos.y() - 4)
            self.pump(0.05)
            self.assertGreater(popup.y(), popup._final_pos.y() - 4)
            self.assertLess(popup.y(), popup._final_pos.y())
            self.pump(0.25)
            self.assertEqual(popup.pos(), popup._final_pos)
            popup.hide()
            self.assertTrue(popup.isVisible())
            self.assertEqual(popup._close_anim.duration(), motion.MENU_CLOSE_DURATION)
            self.assertEqual(
                popup._close_anim.state(), QAbstractAnimation.State.Running
            )
            self.pump(0.08)
            self.assertTrue(popup.isVisible())
            self.assertLess(popup.y(), popup._final_pos.y())
            self.pump(0.15)
            self.assertFalse(popup.isVisible())

        def test_dialog_windows_enter_and_exit_with_motion(self):
            controller = self.make_controller()
            controller.show_settings()
            window = controller.settings_window
            self.assertTrue(window.isVisible())
            self.assertEqual(
                window._enter_pos_anim.duration(), motion.DIALOG_ENTER_DURATION
            )
            self.assertEqual(
                window._enter_opacity_anim.duration(), motion.DIALOG_ENTER_DURATION
            )
            for animation in (
                window._enter_pos_anim,
                window._enter_opacity_anim,
            ):
                self.assertEqual(
                    animation.easingCurve().type(), QEasingCurve.Type.BezierSpline
                )
            self.assertEqual(
                window.pos(), window._rest_pos + QPoint(0, 8)
            )
            self.assertEqual(window.windowOpacity(), 0.0)
            self.pump(0.06)
            self.assertGreater(window.windowOpacity(), 0.0)
            self.assertLess(window.windowOpacity(), 1.0)
            self.assertNotEqual(window.pos(), window._rest_pos)
            self.pump(0.3)
            self.assertAlmostEqual(window.windowOpacity(), 1.0, places=3)
            self.assertEqual(window.pos(), window._rest_pos)
            window.hide()
            self.assertTrue(window.isVisible())
            self.assertEqual(window._exit_pos_anim.duration(), motion.DIALOG_EXIT_DURATION)
            self.pump(0.04)
            self.assertTrue(window.isVisible())
            self.assertLess(window.windowOpacity(), 1.0)
            self.pump(0.25)
            self.assertFalse(window.isVisible())

        def test_reduced_motion_skips_spatial_motion_and_uses_fades(self):
            controller = self.make_controller()
            with mock.patch.object(motion, "animations_enabled", return_value=False):
                switch = M3Switch(get_theme("dark"), checked=False)
                switch.show()
                switch.setChecked(True)
                self.assertEqual(switch._progress, 1.0)
                switch.hide()

                controller.set_mode("classic")
                badge = controller.pill.badge
                self.assertEqual(badge._mode_mix, 1.0)

                controller.show_mode_popup()
                popup = controller.popup
                self.assertEqual(
                    popup._open_anim.state(),
                    QAbstractAnimation.State.Stopped,
                )
                self.assertEqual(
                    popup._open_fade_anim.duration(), motion.REDUCED_FADE_DURATION
                )
                self.assertEqual(
                    popup._open_fade_anim.state(),
                    QAbstractAnimation.State.Running,
                )
                self.assertEqual(popup.pos(), popup._final_pos)
                self.pump(0.15)
                self.assertAlmostEqual(popup.windowOpacity(), 1.0, places=3)
                popup.hide()
                self.assertEqual(
                    popup._close_anim.state(),
                    QAbstractAnimation.State.Stopped,
                )
                self.assertEqual(
                    popup._close_fade_anim.duration(),
                    motion.REDUCED_FADE_DURATION,
                )
                self.assertEqual(
                    popup._close_fade_anim.state(),
                    QAbstractAnimation.State.Running,
                )
                self.pump(0.03)
                self.assertLess(popup.windowOpacity(), 1.0)
                self.pump(0.15)
                self.assertFalse(popup.isVisible())

                controller.show_settings()
                window = controller.settings_window
                self.assertEqual(
                    window._enter_pos_anim.state(),
                    QAbstractAnimation.State.Stopped,
                )
                self.assertEqual(
                    window._enter_opacity_anim.duration(),
                    motion.REDUCED_FADE_DURATION,
                )
                self.assertEqual(window.pos(), window._rest_pos)
                self.pump(0.15)
                self.assertAlmostEqual(window.windowOpacity(), 1.0, places=3)

                controller._show_about()
                about = controller.about_dialog
                self.assertEqual(
                    about._progress_anim.duration(), motion.REDUCED_FADE_DURATION
                )
                self.assertEqual(about._motion_offset, 0.0)
                self.pump(0.15)
                self.assertAlmostEqual(about._progress, 1.0, places=2)
                about_destroyed: list[bool] = []
                about.destroyed.connect(lambda *_: about_destroyed.append(True))
                about.close_overlay()
                self.assertEqual(
                    about._progress_anim.duration(), motion.REDUCED_FADE_DURATION
                )
                self.assertEqual(about._motion_offset, 0.0)
                self.pump(0.03)
                self.assertTrue(about.isVisible())
                self.pump(0.15)
                self.assertTrue(about_destroyed)

                window.hide()
                self.assertEqual(
                    window._exit_pos_anim.state(),
                    QAbstractAnimation.State.Stopped,
                )
                self.pump(0.15)
                self.assertFalse(window.isVisible())

        def test_popup_keyboard_navigation_and_escape(self):
            controller = self.make_controller()
            popup = controller.popup
            controller.show_mode_popup()
            self.pump(0.2)
            self.assertTrue(popup.isVisible())
            self.assertEqual(popup._keyboard_index, 0)
            self.assertFalse(any(row._keyboard_focus for row in popup._rows))
            QTest.keyClick(popup, Qt.Key.Key_Down)
            self.assertEqual(popup._keyboard_index, 1)
            self.assertTrue(popup._rows[1]._keyboard_focus)
            QTest.keyClick(popup, Qt.Key.Key_Return)
            self.pump(0.18)
            self.assertEqual(controller.hook.mode, "unicode")
            self.assertFalse(popup.isVisible())
            controller.show_mode_popup()
            self.pump(0.1)
            QTest.keyClick(popup, Qt.Key.Key_Escape)
            self.assertTrue(popup.isVisible())
            self.pump(0.18)
            self.assertFalse(popup.isVisible())

        def test_popup_tool_rows_open_converter_and_layout_viewer(self):
            controller = self.make_controller()
            popup = controller.popup
            controller.show_mode_popup()
            self.pump(0.15)
            self.assertTrue(popup.isVisible())
            QTest.mouseClick(
                popup.converter_row,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                QPoint(60, 15),
            )
            self.pump(0.15)
            self.assertFalse(popup.isVisible())
            self.assertIsNotNone(controller.converter_window)
            self.assertTrue(controller.converter_window.isVisible())

            controller.show_mode_popup()
            self.pump(0.15)
            QTest.mouseClick(
                popup.viewer_row,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                QPoint(60, 15),
            )
            self.pump(0.15)
            self.assertIsNotNone(controller.layout_viewer_window)
            self.assertTrue(controller.layout_viewer_window.isVisible())

        def test_pill_is_permanently_topmost_without_toggle(self):
            controller = self.make_controller()
            pill = controller.pill
            self.assertTrue(bool(pill.windowFlags() & Qt.WindowType.WindowStaysOnTopHint))
            self.assertTrue(pill.isVisible())
            self.assertTrue(pill._topmost_timer.isActive())
            self.assertFalse(hasattr(controller, "set_always_on_top"))
            pill.ensure_topmost()
            self.assertTrue(bool(pill.windowFlags() & Qt.WindowType.WindowStaysOnTopHint))
            controller.show_settings()
            self.pump(0.1)
            window = controller.settings_window
            self.assertFalse(hasattr(window, "top_switch"))
            self.assertFalse(hasattr(window, "always_on_top_changed"))
            controller.settings.always_on_top = False
            pill.ensure_topmost()
            self.assertTrue(bool(pill.windowFlags() & Qt.WindowType.WindowStaysOnTopHint))
            pill.hide()
            self.assertFalse(pill._topmost_timer.isActive())
            pill.show()
            self.assertTrue(pill._topmost_timer.isActive())
            self.assertFalse(hasattr(controller, "set_opacity"))

        def test_material_appearance_switch_updates_windows_and_persists(self):
            controller = self.make_controller()
            controller.show_converter()
            controller.show_layout_viewer()
            controller.show_settings()
            self.pump(0.1)
            self.assertEqual(controller.theme.key, "dark")
            self.assertEqual(controller.pill._theme.key, "dark")
            self.assertEqual(controller.converter_window._theme.key, "dark")
            self.assertEqual(controller.layout_viewer_window._theme.key, "dark")
            self.assertEqual(controller.settings_window._theme.key, "dark")

            controller.set_appearance("light")
            self.assertIsNotNone(controller._theme_animation)
            self.assertEqual(
                controller._theme_animation.duration(), motion.THEME_DURATION
            )
            self.assertEqual(
                controller._theme_animation.easingCurve().type(),
                QEasingCurve.Type.BezierSpline,
            )
            self.pump(0.08)
            self.assertNotEqual(controller.theme.key, "light")
            self.pump(0.32)
            self.assertIsNone(controller._theme_animation)
            self.assertEqual(controller.theme.key, "light")
            self.assertEqual(controller.pill._theme.key, "light")
            self.assertEqual(controller.converter_window._theme.key, "light")
            self.assertEqual(controller.layout_viewer_window._theme.key, "light")
            self.assertEqual(controller.settings_window._theme.key, "light")
            self.assertEqual(controller.settings.appearance, "light")
            controller.set_appearance("bogus")
            self.assertEqual(controller.theme.key, "light")
            controller._flush_save()
            self.assertEqual(load_settings(self.settings_path).appearance, "light")

        def test_hotkeys_change_configures_hook_pill_and_settings(self):
            controller = self.make_controller()
            self.assertTrue(controller.set_hotkeys("7", "8", "9", "G", "0", "4", "5"))
            expected = {
                "classic": "7",
                "unicode": "8",
                "english": "9",
                "voice": "G",
                "converter": "0",
                "viewer": "4",
                "settings": "5",
            }
            self.assertEqual(controller.hotkeys, expected)
            self.assertEqual(controller.hook._hotkey_map[ord("7")], "classic")
            self.assertEqual(controller.hook._hotkey_map[ord("8")], "unicode")
            self.assertEqual(controller.hook._hotkey_map[ord("9")], "english")
            self.assertEqual(controller.hook._hotkey_map[ord("0")], "converter")
            self.assertEqual(controller.hook._hotkey_map[ord("4")], "viewer")
            self.assertEqual(controller.hook._hotkey_map[ord("5")], "settings")
            self.assertEqual(controller.hook._voice_hotkey, "G")
            self.assertEqual(controller.settings.hotkey_classic, "7")
            self.assertEqual(controller.settings.hotkey_voice, "G")
            self.assertEqual(controller.settings.hotkey_converter, "0")
            controller.set_mode("unicode")
            self.pump(0.05)
            self.assertEqual(controller.pill.mode(), "unicode")
            self.assertFalse(hasattr(controller.pill, "hint"))

            self.assertFalse(controller.set_hotkeys("7", "7", "9", "G", "0", "4", "5"))
            self.assertFalse(controller.set_hotkeys("7", "8", "9", "G", "0", "4", "4"))
            self.assertFalse(controller.set_hotkeys("7", "8", "9", "C", "0", "4", "5"))
            self.assertFalse(controller.set_hotkeys("x", "8", "9", "G", "0", "4", "5"))
            self.assertEqual(controller.hotkeys, expected)
            controller._flush_save()
            loaded = load_settings(self.settings_path)
            self.assertEqual(loaded.hotkey_unicode, "8")
            self.assertEqual(loaded.hotkey_voice, "G")
            self.assertEqual(loaded.hotkey_settings, "5")

        def test_voice_hotkey_event_toggles_voice_typing(self):
            controller = self.make_controller()
            with mock.patch.object(controller, "toggle_voice_typing") as toggle:
                controller.hook.events.put(("voice", "toggle"))
                controller._drain_hook_events()
                toggle.assert_called_once()

        def test_action_hotkey_events_open_tools(self):
            controller = self.make_controller()
            with (
                mock.patch.object(controller, "show_converter") as converter,
                mock.patch.object(controller, "show_layout_viewer") as viewer,
                mock.patch.object(controller, "show_settings") as settings,
            ):
                for action in ("converter", "viewer", "settings"):
                    controller.hook.events.put(("action", action))
                controller._drain_hook_events()
                converter.assert_called_once()
                viewer.assert_called_once()
                settings.assert_called_once()

        # Tray, minimize and close behavior
        def test_minimize_button_hides_pill_to_tray_and_tray_restores(self):
            controller = self.make_controller(mode="classic")
            pill = controller.pill
            QTest.mouseClick(
                pill.tray_button,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                QPoint(17, 17),
            )
            self.pump(0.1)
            self.assertFalse(pill.isVisible())
            self.assertTrue(controller.popup.isHidden())
            self.assertFalse(controller._cleaned_up)
            self.assertEqual(controller.hook.mode, "classic")

            controller._on_tray_activated(QSystemTrayIcon.ActivationReason.DoubleClick)
            self.pump(0.08)
            self.assertTrue(pill.isVisible())
            self.assertFalse(controller._cleaned_up)

            controller.minimize_to_tray()
            self.pump(0.05)
            self.assertFalse(pill.isVisible())
            controller._on_tray_activated(QSystemTrayIcon.ActivationReason.Trigger)
            self.pump(0.05)
            self.assertTrue(pill.isVisible())

        def test_close_button_exits_completely(self):
            controller = self.make_controller(mode="unicode")
            pill = controller.pill
            with mock.patch.object(controller.app, "quit") as app_quit:
                QTest.mouseClick(
                    pill.close_button,
                    Qt.MouseButton.LeftButton,
                    Qt.KeyboardModifier.NoModifier,
                    QPoint(14, 14),
                )
                self.pump(0.1)
            app_quit.assert_called_once()
            self.assertTrue(controller._cleaned_up)
            self.assertFalse(pill.isVisible())
            self.assertFalse(controller.hook.is_running)
            self.assertFalse(controller._event_timer.isActive())

        def test_pill_move_persists_position(self):
            controller = self.make_controller()
            controller._on_pill_moved(QPoint(140, 120))
            self.assertEqual((controller.pill.x(), controller.pill.y()), (140, 120))
            controller._flush_save()
            saved = load_settings(self.settings_path)
            self.assertEqual((saved.pill_x, saved.pill_y), (140, 120))

        def test_pill_defaults_flush_to_top_and_snaps_at_top(self):
            controller = self.make_controller()
            pill = controller.pill
            area = QGuiApplication.primaryScreen().availableGeometry()
            self.assertEqual(pill.y() + pill.CONTENT_Y, area.top())
            self.assertEqual(
                pill.x() + pill.CONTENT_X,
                area.x() + area.width() - pill.PILL_W - 16,
            )
            controller._on_pill_moved(QPoint(100, area.top() - pill.CONTENT_Y))
            self.assertEqual(pill.y() + pill.CONTENT_Y, area.top())
            controller._on_pill_moved(QPoint(100, area.top()))
            self.assertEqual(pill.y() + pill.CONTENT_Y, area.top())

        # Tools
        def test_tray_icon_uses_supplied_bird_logo_for_all_modes(self):
            dark = get_theme("dark")
            light = get_theme("light")
            icons = [
                make_tray_icon("classic", dark),
                make_tray_icon("unicode", dark),
                make_tray_icon("english", light),
            ]
            self.assertTrue(all(icon is icons[0] for icon in icons))
            self.assertFalse(icons[0].isNull())
            self.assertTrue(len(icons[0].availableSizes()) >= 8)

        def test_material_component_measurements_and_focus(self):
            controller = self.make_controller()
            controller.show_converter()
            controller.show_layout_viewer()
            controller.show_settings()
            self.pump(0.12)
            converter = controller.converter_window
            viewer = controller.layout_viewer_window
            settings = controller.settings_window
            self.assertFalse(settings.startup_switch.hasFocus())
            self.assertFalse(settings.startup_switch._keyboard_focus)
            self.assertEqual(converter.width(), 600)
            self.assertEqual(converter.panel_rect().width(), 560)
            self.assertEqual(viewer.width(), 600)
            self.assertEqual(viewer.panel_rect().height(), 520)
            self.assertEqual(settings.width(), 600)
            self.assertEqual(settings.panel_rect().width(), 560)
            self.assertEqual(converter.source_edit.label(), "Classic Text (ANSI)")
            self.assertEqual(converter.source_edit._edit.font().family(), "Sthiti")
            self.assertEqual(converter.output_edit.label(), "Converted Unicode Text")
            self.assertEqual(converter.convert_button.height(), 48)
            self.assertEqual(converter.copy_button.height(), 48)
            self.assertEqual(settings.classic_row.height(), 48)
            self.assertEqual(settings.classic_row.combo.height(), 44)
            self.assertEqual(settings.about_row.height(), 48)
            self.assertEqual(settings.startup_switch.width(), 64)
            self.assertEqual(settings.startup_switch.height(), 48)
            self.assertEqual(settings.appearance_segment.height(), 48)
            self.assertEqual(settings.title_bar.logo.width(), 24)
            self.assertIsNone(settings.title_bar.minimize_button)
            self.assertEqual(settings.title_bar.close_button.width(), 48)
            self.assertEqual(settings.title_bar.close_button._icon_size, 24)
            self.assertEqual(
                settings.startup_switch.focusPolicy(), Qt.FocusPolicy.StrongFocus
            )
            self.assertEqual(
                settings.appearance_segment.focusPolicy(), Qt.FocusPolicy.StrongFocus
            )
            self.assertEqual(
                settings.about_row.focusPolicy(), Qt.FocusPolicy.StrongFocus
            )
            self.assertEqual(
                converter.convert_button.focusPolicy(), Qt.FocusPolicy.StrongFocus
            )
            self.assertFalse(hasattr(controller.pill, "hint"))
            self.assertEqual(controller.pill.badge.height(), 44)
            self.assertGreaterEqual(
                controller.pill.converter_button.x(),
                controller.pill.badge.x() + controller.pill.badge.width(),
            )

        def test_connected_button_group_keyboard_selection(self):
            controller = self.make_controller()
            controller.show_settings()
            self.pump(0.1)
            group = controller.settings_window.appearance_segment
            self.assertEqual(group.current(), "dark")
            group.setFocus(Qt.FocusReason.TabFocusReason)
            QTest.keyClick(group, Qt.Key.Key_Right)
            self.assertEqual(group._focus_index, 1)
            QTest.keyClick(group, Qt.Key.Key_Left)
            self.assertEqual(group._focus_index, 0)
            QTest.keyClick(group, Qt.Key.Key_Space)
            self.pump(0.08)
            self.assertEqual(group.current(), "light")
            self.assertEqual(controller.settings.appearance, "light")
            self.pump(0.32)
            self.assertEqual(controller.theme.key, "light")
            self.assertAlmostEqual(group._indicator_pos, 0.0, places=2)

        def test_settings_switch_keyboard_toggle(self):
            switch = M3Switch(get_theme("dark"), checked=True)
            switch.show()
            switch.setFocus(Qt.FocusReason.TabFocusReason)
            self.assertTrue(switch.isChecked())
            QTest.keyClick(switch, Qt.Key.Key_Return)
            self.pump(0.05)
            self.assertFalse(switch.isChecked())
            QTest.keyClick(switch, Qt.Key.Key_Space)
            self.pump(0.05)
            self.assertTrue(switch.isChecked())
            switch.hide()

        def test_switch_toggle_animates_smoothly(self):
            switch = M3Switch(get_theme("dark"), checked=False)
            switch.show()
            self.pump(0.05)
            self.assertEqual(switch._progress, 0.0)
            switch.setChecked(True)
            self.pump(0.08)
            self.assertGreater(switch._progress, 0.0)
            self.assertLess(switch._progress, 1.0)
            self.pump(0.3)
            self.assertAlmostEqual(switch._progress, 1.0, places=2)
            switch.setChecked(False)
            self.pump(0.08)
            self.assertLess(switch._progress, 1.0)
            self.assertGreater(switch._progress, 0.0)
            self.pump(0.3)
            self.assertAlmostEqual(switch._progress, 0.0, places=2)
            switch.hide()

        def test_converter_window_live_convert_copy_and_clear(self):
            controller = self.make_controller()
            controller.show_converter()
            self.pump(0.1)
            window = controller.converter_window
            self.assertIsNotNone(window)
            self.assertEqual(
                window.output_edit.toPlainText(),
                "আমি বাংলায় গান গাই, বাংলা আমার ভাষা",
            )
            self.assertFalse(hasattr(window, "swap_button"))
            self.assertFalse(hasattr(window, "swap_direction"))

            window.source_edit.setPlainText("Avgvi †mvbvi evsjv")
            self.pump(0.25)  # debounce is 110 ms
            self.assertEqual(window.output_edit.toPlainText(), "আমার সোনার বাংলা")
            self.assertEqual(
                window.output_edit._edit.font().family(), "Noto Serif Bengali W94"
            )

            QTest.mouseClick(
                window.copy_button,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                QPoint(20, 15),
            )
            self.pump(0.05)
            self.assertEqual(QApplication.clipboard().text(), "আমার সোনার বাংলা")
            self.assertEqual(window.copy_button._label, "Copied")

            QTest.mouseClick(
                window.clear_button,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                QPoint(20, 15),
            )
            self.pump(0.05)
            self.assertEqual(window.source_edit.toPlainText(), "")
            self.assertEqual(window.output_edit.toPlainText(), "")

        def test_converter_uses_bundled_converter_and_converts_files(self):
            from test_converter import make_sample_docx

            controller = self.make_controller()
            controller.show_converter()
            self.pump(0.1)
            window = controller.converter_window
            self.assertEqual((window.width(), window.height()), (600, 720))
            self.assertEqual(window.mode_tabs.height(), 48)
            self.assertEqual(window.keep_latin_edit.height(), 76)
            self.assertEqual(window.file_picker.button.height(), 48)
            self.assertEqual(window.format_combo.height(), 64)
            self.assertEqual(window.format_combo.width(), 280)

            window.source_edit.setPlainText("wbwØ©avq")
            self.pump(0.25)
            self.assertEqual(window.output_edit.toPlainText(), "নির্দ্বিধায়")

            window.keep_latin_edit.setPlainText("DNA")
            window.source_edit.setPlainText("DNA wbwØ©avq")
            self.pump(0.25)
            self.assertEqual(window.output_edit.toPlainText(), "DNA নির্দ্বিধায়")

            window.mode_tabs.set_current("files")
            window._switch_tab("files")
            self.assertIs(window.stack.currentWidget(), window.files_page)
            docx = Path(self.tmp.name) / "sample.docx"
            make_sample_docx(docx)
            out_dir = Path(self.tmp.name) / "out"
            with mock.patch.object(
                tools_module.QFileDialog,
                "getOpenFileNames",
                return_value=([str(docx)], ""),
            ):
                window.file_picker.button.clicked.emit()
            self.assertEqual(Path(window.selected_file), docx)
            self.assertEqual([Path(path) for path in window.selected_files], [docx])
            self.assertEqual(window.file_picker.button._label, "Choose Files")
            self.assertEqual(Path(window.output_picker.label.toolTip()), docx.parent)
            with mock.patch.object(
                tools_module.QFileDialog,
                "getExistingDirectory",
                return_value=str(out_dir),
            ):
                window.output_picker.button.clicked.emit()
            self.assertEqual(Path(window.output_dir), out_dir)
            self.assertEqual(window.format_combo.currentData(), None)
            window.keep_latin_edit.setPlainText("DNA")
            window.file_convert_button.clicked.emit()
            deadline = time.monotonic() + 30
            while window._converting_file and time.monotonic() < deadline:
                self.pump(0.05)
            self.assertFalse(window._converting_file)
            output_odt = out_dir / "sample_unicode.odt"
            self.assertTrue(output_odt.is_file())
            with zipfile.ZipFile(output_odt) as archive:
                content = archive.read("content.xml").decode("utf-8")
            self.assertIn("DNA", content)
            self.assertIn("নির্দ্বিধায়", content)
            self.assertTrue(window.file_status.text().startswith("Created:"))
            self.assertIn("sample_unicode.odt", window.file_status.text())

        def test_converter_selects_and_converts_multiple_files(self):
            from test_converter import make_sample_docx

            controller = self.make_controller()
            controller.show_converter()
            self.pump(0.1)
            window = controller.converter_window
            window.mode_tabs.set_current("files")
            window._switch_tab("files")
            first = Path(self.tmp.name) / "first.docx"
            second = Path(self.tmp.name) / "second.docx"
            make_sample_docx(first, "wbwØ©avq")
            make_sample_docx(second, "evsjv")
            out_dir = Path(self.tmp.name) / "multi_out"
            window._output_custom = True
            window.output_dir = str(out_dir)
            window.output_picker.set_value(window.output_dir)
            with mock.patch.object(
                tools_module.QFileDialog,
                "getOpenFileNames",
                return_value=([str(first), str(second)], ""),
            ):
                window.file_picker.button.clicked.emit()
            self.assertEqual(window.selected_files, [str(first), str(second)])
            self.assertEqual(Path(window.selected_file), first)
            self.assertEqual(window.file_convert_button._label, "Convert Files")
            self.assertIn("2 files selected", window.file_picker.label.toolTip())
            self.assertIn("first.docx", window.file_picker.label.toolTip())
            self.assertIn("second.docx", window.file_picker.label.toolTip())
            self.assertIn("2 files selected", window.file_status.text())

            window.file_convert_button.clicked.emit()
            self.assertTrue(window._converting_file)
            self._wait_for_conversion(window)
            first_out = out_dir / "first_unicode.odt"
            second_out = out_dir / "second_unicode.odt"
            self.assertTrue(first_out.is_file())
            self.assertTrue(second_out.is_file())
            self.assertEqual(
                window.last_output_files, [str(first_out), str(second_out)]
            )
            self.assertEqual(window.last_outputs[str(first)], str(first_out))
            self.assertEqual(window.last_outputs[str(second)], str(second_out))
            self.assertTrue(window.file_status.text().startswith("Created 2 files:"))
            self.assertEqual(window.file_convert_button._label, "Convert Files")
            with zipfile.ZipFile(first_out) as archive:
                self.assertIn("নির্দ্বিধায়", archive.read("content.xml").decode("utf-8"))
            with zipfile.ZipFile(second_out) as archive:
                self.assertIn("বাংলা", archive.read("content.xml").decode("utf-8"))

        def test_converter_multiple_files_reports_partial_failure(self):
            from test_converter import make_sample_docx

            controller = self.make_controller()
            controller.show_converter()
            self.pump(0.1)
            window = controller.converter_window
            window.mode_tabs.set_current("files")
            window._switch_tab("files")
            first = Path(self.tmp.name) / "good.docx"
            second = Path(self.tmp.name) / "bad.docx"
            make_sample_docx(first)
            make_sample_docx(second)
            out_dir = Path(self.tmp.name) / "partial_out"
            window._output_custom = True
            window.output_dir = str(out_dir)
            window.output_picker.set_value(window.output_dir)
            with mock.patch.object(
                tools_module.QFileDialog,
                "getOpenFileNames",
                return_value=([str(first), str(second)], ""),
            ):
                window.file_picker.button.clicked.emit()
            real_convert = tools_module.convert_file_ui

            def flaky(source, *args, **kwargs):
                if Path(source) == second:
                    raise ValueError("boom")
                return real_convert(source, *args, **kwargs)

            with mock.patch.object(tools_module, "convert_file_ui", side_effect=flaky):
                window.file_convert_button.clicked.emit()
                self._wait_for_conversion(window)
            self.assertTrue((out_dir / "good_unicode.odt").is_file())
            self.assertFalse((out_dir / "bad_unicode.odt").exists())
            self.assertEqual(window.last_file_errors, [(str(second), "ValueError: boom")])
            self.assertEqual(
                window.file_status.text(),
                "Converted 1 of 2 files. Failed: bad.docx",
            )
            self.assertTrue(window._file_status_error)
            self.assertEqual(window.file_convert_button._label, "Convert Files")

        def test_converter_rejects_unsupported_extension_in_multi_select(self):
            from test_converter import make_sample_docx

            controller = self.make_controller()
            controller.show_converter()
            self.pump(0.1)
            window = controller.converter_window
            window.mode_tabs.set_current("files")
            window._switch_tab("files")
            docx = Path(self.tmp.name) / "valid.docx"
            make_sample_docx(docx)
            bad = Path(self.tmp.name) / "notes.txt"
            bad.write_text("plain", encoding="utf-8")
            with mock.patch.object(
                tools_module.QFileDialog,
                "getOpenFileNames",
                return_value=([str(docx), str(bad)], ""),
            ):
                window.file_picker.button.clicked.emit()
            self.assertEqual(window.selected_files, [])
            self.assertEqual(window.selected_file, "")
            self.assertEqual(window.file_status.text(), "Choose .pdf or .docx files.")
            self.assertTrue(window._file_status_error)

        def _choose_docx_for_conversion(self, controller):
            from test_converter import make_sample_docx

            controller.show_converter()
            self.pump(0.1)
            window = controller.converter_window
            window.mode_tabs.set_current("files")
            window._switch_tab("files")
            docx = Path(self.tmp.name) / "sample.docx"
            make_sample_docx(docx)
            with mock.patch.object(
                tools_module.QFileDialog,
                "getOpenFileNames",
                return_value=([str(docx)], ""),
            ):
                window.file_picker.button.clicked.emit()
            self.assertEqual(Path(window.selected_file), docx)
            window.output_dir = str(docx.parent)
            window.output_picker.set_value(window.output_dir)
            return window, docx

        def _wait_for_conversion(self, window) -> None:
            deadline = time.monotonic() + 30
            while window._converting_file and time.monotonic() < deadline:
                self.pump(0.05)
            self.assertFalse(window._converting_file)

        def test_converter_docx_notice_material3_and_use_odt(self):
            controller = self.make_controller()
            window, docx = self._choose_docx_for_conversion(controller)
            window._select_format("docx")
            window.file_convert_button.clicked.emit()
            self.assertFalse(window._converting_file)
            dialog = window.docx_dialog
            self.assertIsNotNone(dialog)
            self.assertTrue(dialog.isVisible())
            self.assertEqual(dialog.headline.text(), "Keep this file as DOCX?")
            self.assertEqual(
                dialog.body_label.text(),
                "Saving as ODF (.odt) helps your data move between computers and "
                "operating systems without vendor lock-in or license fees. Keeping "
                "DOCX may limit this, and your document may look or behave "
                "differently outside Microsoft Word.",
            )
            self.assertEqual(
                dialog.use_odt_button._label, "Use ODT (Recommended)"
            )
            self.assertEqual(dialog.keep_docx_button._label, "Keep DOCX")
            self.assertEqual(
                dialog.remember_checkbox.text(), "Remember my choice"
            )
            self.assertFalse(dialog.remember_checkbox.isChecked())
            self.assertEqual(dialog.geometry(), window.panel_rect().toRect())
            self.assertEqual(
                dialog._progress_anim.duration(), motion.DIALOG_ENTER_DURATION
            )
            self.assertEqual(
                dialog._progress_anim.easingCurve().type(),
                QEasingCurve.Type.BezierSpline,
            )
            self.assertEqual(
                dialog.remember_checkbox._check_anim.duration(),
                motion.SELECTION_DURATION,
            )
            dialog.remember_checkbox.setChecked(True)
            self.pump(0.25)
            self.assertEqual(dialog.remember_checkbox._check, 1.0)

            dialog.close_overlay()
            self.pump(0.25)
            self.assertFalse(dialog.isVisible())
            self.assertFalse(window._converting_file)
            self.assertEqual(window.last_outputs, {})

            window._select_format("docx")
            window.file_convert_button.clicked.emit()
            self.assertTrue(dialog.isVisible())
            dialog.remember_checkbox.setChecked(False)
            dialog.use_odt_button.clicked.emit()
            self.assertTrue(window._converting_file)
            self.assertEqual(window.format_combo.currentData(), "odt")
            self._wait_for_conversion(window)
            output_odt = Path(self.tmp.name) / "sample_unicode.odt"
            self.assertTrue(output_odt.is_file())
            with zipfile.ZipFile(output_odt) as archive:
                content = archive.read("content.xml").decode("utf-8")
                self.assertEqual(
                    archive.read("mimetype"),
                    b"application/vnd.oasis.opendocument.text",
                )
            self.assertIn("নির্দ্বিধায়", content)
            self.assertEqual(list(window.last_outputs), ["odt"])
            self.assertFalse((Path(self.tmp.name) / "sample_unicode.docx").exists())
            self.pump(0.25)
            self.assertFalse(dialog.isVisible())
            self.assertEqual(window.docx_choice, "")

        def test_converter_docx_notice_remember_keep_docx(self):
            controller = self.make_controller()
            window, _docx = self._choose_docx_for_conversion(controller)
            window._select_format("docx")
            window.file_convert_button.clicked.emit()
            dialog = window.docx_dialog
            self.assertTrue(dialog.isVisible())
            dialog.remember_checkbox.setChecked(True)
            dialog.keep_docx_button.clicked.emit()
            self.assertTrue(window._converting_file)
            self._wait_for_conversion(window)
            self.assertEqual(list(window.last_outputs), ["docx"])
            self.assertTrue(
                (Path(self.tmp.name) / "sample_unicode.docx").is_file()
            )
            self.assertEqual(window.docx_choice, "docx")
            controller._flush_save()
            self.assertEqual(load_settings(self.settings_path).docx_choice, "docx")
            self.pump(0.25)
            self.assertFalse(dialog.isVisible())

            window._select_format("docx")
            with mock.patch.object(
                window, "_show_docx_notice"
            ) as notice_mock:
                window.file_convert_button.clicked.emit()
                notice_mock.assert_not_called()
            self._wait_for_conversion(window)
            self.assertEqual(list(window.last_outputs), ["docx"])

        def test_converter_docx_remembered_odt_skips_notice(self):
            controller = self.make_controller(docx_choice="odt")
            window, _docx = self._choose_docx_for_conversion(controller)
            window._select_format("docx")
            with mock.patch.object(
                window, "_show_docx_notice"
            ) as notice_mock:
                window.file_convert_button.clicked.emit()
                notice_mock.assert_not_called()
            self.assertEqual(window.format_combo.currentData(), "odt")
            self._wait_for_conversion(window)
            self.assertEqual(list(window.last_outputs), ["odt"])
            self.assertTrue(
                (Path(self.tmp.name) / "sample_unicode.odt").is_file()
            )

        def test_m3_select_dropdown_is_menu_style_and_selects(self):
            controller = self.make_controller()
            controller.show_converter()
            self.pump(0.1)
            window = controller.converter_window
            window.mode_tabs.set_current("files")
            window._switch_tab("files")
            combo = window.format_combo
            self.assertEqual(combo._label, "Output format")
            combo.showPopup()
            self.pump(0.05)
            popup = combo._popup
            self.assertIsNotNone(popup)
            self.assertTrue(popup.isVisible())
            self.assertEqual(popup._panel_width, 280)
            self.assertEqual(popup._open_anim.duration(), motion.MENU_OPEN_DURATION)
            self.assertEqual(
                popup._open_anim.easingCurve().type(),
                QEasingCurve.Type.BezierSpline,
            )
            self.assertEqual(
                popup._close_anim.duration(), motion.MENU_CLOSE_DURATION
            )
            self.assertEqual(len(popup._labels), len(window.FILE_FORMATS))
            QTest.mouseClick(
                popup,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                popup._row_rect(1).center().toPoint(),
            )
            self.assertTrue(popup.isVisible())
            self.assertIsNotNone(combo._popup)
            self.pump(0.18)
            self.assertEqual(combo.currentIndex(), 1)
            self.assertEqual(combo.currentData(), "odt")
            self.assertIsNone(combo._popup)

            combo.showPopup()
            self.pump(0.05)
            popup = combo._popup
            QTest.keyClick(popup, Qt.Key.Key_Down)
            QTest.keyClick(popup, Qt.Key.Key_Down)
            QTest.keyClick(popup, Qt.Key.Key_Return)
            self.assertTrue(popup.isVisible())
            self.pump(0.18)
            self.assertEqual(combo.currentIndex(), 3)
            self.assertEqual(combo.currentData(), "docx")
            self.assertIsNone(combo._popup)

        def test_hotkey_dropdowns_dismiss_outside_and_toggle_like_pill_menu(self):
            controller = self.make_controller()
            controller.show_settings()
            self.pump(0.3)
            window = controller.settings_window
            for row in (
                window.classic_row,
                window.unicode_row,
                window.english_row,
                window.voice_row,
                window.converter_row,
                window.viewer_row,
                window.settings_row,
            ):
                combo = row.combo
                combo.showPopup()
                self.pump(0.05)
                popup = combo._popup
                self.assertIsNotNone(popup)
                self.assertTrue(popup.isVisible())
                self.assertTrue(combo._open)
                QTest.mouseClick(
                    window.title_bar.title_label,
                    Qt.MouseButton.LeftButton,
                    Qt.KeyboardModifier.NoModifier,
                    QPoint(10, 10),
                )
                self.assertTrue(popup.isVisible())
                self.assertFalse(combo._open)
                self.pump(0.18)
                self.assertIsNone(combo._popup)

            combo = window.classic_row.combo
            QTest.mouseClick(
                combo,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                QPoint(20, 20),
            )
            self.pump(0.05)
            self.assertTrue(combo._open)
            self.assertIsNotNone(combo._popup)
            QTest.mouseClick(
                combo,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                QPoint(20, 20),
            )
            self.assertFalse(combo._open)
            self.pump(0.18)
            self.assertIsNone(combo._popup)

        def test_bundled_unicode_font_is_default_for_bengali(self):
            from das_keyboard.theme import bn_family, bn_font, register_bundled_fonts

            register_bundled_fonts()
            self.assertEqual(bn_family(), "Noto Serif Bengali W94")
            self.assertEqual(bn_font(17).family(), "Noto Serif Bengali W94")

        def test_bundled_sthiti_font_is_registered_and_classic_names_kept(self):
            self.assertEqual(classic_font(16).family(), "Sthiti")
            self.assertEqual(MODE_MENU_LABELS["classic"], "Classic / ক্লাসিক")
            self.assertEqual(MODE_TOOLTIPS["classic"], "Classic layout (ANSI)")

            controller = self.make_controller(mode="classic")
            controller.show_layout_viewer()
            self.pump(0.1)
            viewer = controller.layout_viewer_window
            self.assertEqual(viewer.view_mode, "classic")
            self.assertEqual(viewer.canvas._layout.name, "Classic")

        def test_layout_viewer_switches_maps_and_caches_pixmap(self):
            controller = self.make_controller()
            controller.show_layout_viewer()
            self.pump(0.1)
            window = controller.layout_viewer_window
            self.assertIsNotNone(window)
            self.assertEqual(window.view_mode, "unicode")
            self.assertEqual(window.canvas._layout_name, "unicode")
            window.canvas.repaint()
            self.pump(0.03)
            first_cache = window.canvas._cache
            self.assertIsNotNone(first_cache)
            window.canvas.repaint()
            self.pump(0.03)
            self.assertIs(window.canvas._cache, first_cache)  # cached, not re-rendered

            window.set_view_mode("classic")
            self.pump(0.03)
            self.assertEqual(window.view_mode, "classic")
            self.assertEqual(window.canvas._layout_name, "classic")
            window.canvas.repaint()
            self.pump(0.03)
            self.assertIsNotNone(window.canvas._cache)
            self.assertIsNot(window.canvas._cache, first_cache)

            window.set_view_mode("unicode")
            window.canvas.repaint()
            self.pump(0.03)
            self.assertIs(window.canvas._cache, first_cache)  # cached per layout

        def test_settings_window_controls_apply_live(self):
            controller = self.make_controller()
            controller.show_settings()
            self.pump(0.1)
            window = controller.settings_window
            self.assertIsNotNone(window)
            self.assertFalse(hasattr(window, "top_switch"))
            self.assertIsInstance(window.title_bar.logo, TitleIcon)
            self.assertEqual(window.title_bar.logo._icon_name, "settings")
            self.assertEqual(window.classic_row.letter(), "1")
            self.assertEqual(window.unicode_row.letter(), "2")
            self.assertEqual(window.english_row.letter(), "3")
            self.assertEqual(window.voice_row.letter(), "WIN")
            self.assertEqual(window.converter_row.letter(), "4")
            self.assertEqual(window.viewer_row.letter(), "5")
            self.assertEqual(window.settings_row.letter(), "6")

            self.assertFalse(hasattr(window, "opacity_slider"))
            self.assertEqual(window.appearance_segment.current(), "dark")
            self.assertFalse(hasattr(window, "theme_segment"))

            window.classic_row.combo.setCurrentText("7")
            self.pump(0.05)
            self.assertEqual(controller.hotkeys["classic"], "7")
            self.assertEqual(window.classic_row.letter(), "7")

            window.voice_row.combo.setCurrentText("G")
            self.pump(0.05)
            self.assertEqual(controller.hotkeys["voice"], "G")
            self.assertEqual(window.voice_row.letter(), "G")

            window.converter_row.combo.setCurrentText("0")
            self.pump(0.05)
            self.assertEqual(controller.hotkeys["converter"], "0")
            self.assertEqual(window.converter_row.letter(), "0")

            # Conflict is rejected and the combo reverts.
            with mock.patch.object(QMessageBox, "warning") as warning:
                window.unicode_row.combo.setCurrentText("7")
                self.pump(0.08)
            self.assertEqual(warning.call_count, 1)
            self.assertEqual(
                controller.hotkeys,
                {
                    "classic": "7",
                    "unicode": "2",
                    "english": "3",
                    "voice": "G",
                    "converter": "0",
                    "viewer": "5",
                    "settings": "6",
                },
            )
            self.assertEqual(window.unicode_row.letter(), "2")

        def test_about_dialog_is_minimal_m3_dialog(self):
            controller = self.make_controller()
            controller.show_settings()
            self.pump(0.1)
            window = controller.settings_window
            QTest.mouseClick(
                window.about_row,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                QPoint(120, 28),
            )
            self.pump(0.1)
            dialog = controller.about_dialog
            self.assertTrue(dialog.isVisible())
            self.assertEqual(
                dialog._progress_anim.duration(), motion.DIALOG_ENTER_DURATION
            )
            self.assertLess(dialog._progress, 1.0)
            self.assertEqual(dialog.headline.text(), "About DAS Keyboard")
            self.assertEqual(dialog.copyright_label.text(), "Copyright Arnab Das 2026")
            self.assertEqual(
                dialog.license_label.text(),
                "License: GNU Affero General Public License v3.0 or later",
            )
            self.assertLessEqual(dialog.panel.width(), 560)
            self.assertEqual(dialog.parentWidget(), window)
            destroyed: list[bool] = []
            dialog.destroyed.connect(lambda *_: destroyed.append(True))
            self.pump(0.25)
            self.assertAlmostEqual(dialog._progress, 1.0, places=2)
            QTest.mouseClick(
                dialog.ok_button,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                QPoint(dialog.ok_button.width() // 2, dialog.ok_button.height() // 2),
            )
            self.assertTrue(dialog.isVisible())
            self.assertTrue(dialog._closing)
            self.assertEqual(
                dialog._progress_anim.duration(), motion.DIALOG_EXIT_DURATION
            )
            self.pump(0.03)
            self.assertTrue(dialog.isVisible())
            self.pump(0.2)
            self.assertTrue(destroyed)

        def test_settings_launch_on_startup_uses_autostart_and_reverts_on_error(self):
            with mock.patch.object(autostart, "is_enabled", return_value=False):
                controller = self.make_controller()
                controller.show_settings()
            self.pump(0.1)
            window = controller.settings_window
            self.assertFalse(window.startup_switch.isChecked())
            with mock.patch.object(autostart, "set_enabled") as set_enabled, mock.patch.object(
                autostart, "is_enabled", return_value=True
            ):
                window.startup_switch.setChecked(True)
                self.pump(0.08)
            set_enabled.assert_called_once_with(True)
            self.assertTrue(controller._startup_enabled)
            self.assertTrue(window.startup_switch.isChecked())

            with mock.patch.object(
                autostart, "set_enabled", side_effect=OSError("denied")
            ), mock.patch.object(autostart, "is_enabled", return_value=False), mock.patch.object(
                QMessageBox, "warning"
            ) as warning:
                window.startup_switch.setChecked(False)
                self.pump(0.08)
            self.assertEqual(warning.call_count, 1)
            self.assertFalse(window.startup_switch.isChecked())

        def test_self_test_reports_success(self):
            report_path = Path(self.tmp.name) / "selftest.json"
            result = run_self_test(str(report_path))
            self.assertEqual(result, 0)
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertTrue(report["ok"])
            self.assertTrue(report["converter_ok"])
            self.assertTrue(report["pill_flags_ok"])
            self.assertTrue(report["bird_asset_ok"])
            self.assertTrue(report["classic_font_ok"])
            self.assertTrue(report["unicode_font_ok"])
            self.assertTrue(report["file_converter_ok"])
            self.assertTrue(report["odt_converter_ok"])
            self.assertTrue(report["voice_ok"])
            self.assertEqual(report["sample"], "কো")
            self.assertEqual(report["classic_sample"], "Av")


    class AutostartHelperTests(unittest.TestCase):
        def test_build_command_quotes_script_and_interpreter(self):
            with mock.patch.object(autostart.sys, "frozen", False, create=True):
                command = autostart.build_autostart_command()
            self.assertIn("main.py", command)
            self.assertTrue(command.startswith('"') and '" "' in command)

        def test_build_command_uses_frozen_executable(self):
            with mock.patch.object(autostart.sys, "frozen", True, create=True), mock.patch.object(
                autostart.sys, "executable", r"C:\Apps\DAS Keyboard\DAS Keyboard.exe"
            ):
                command = autostart.build_autostart_command()
            self.assertEqual(command, r'"C:\Apps\DAS Keyboard\DAS Keyboard.exe"')


if __name__ == "__main__":
    unittest.main()
