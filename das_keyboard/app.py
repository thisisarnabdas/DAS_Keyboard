# SPDX-License-Identifier: AGPL-3.0-or-later
"""Qt UI controller for DAS Keyboard.

The UI layer owns only Qt windows, tray integration, themes and geometry.
Settings, hook control, hotkey validation and autostart live in backend.py.
"""

from __future__ import annotations

import os
import queue
import sys

from PySide6.QtCore import QPoint, QSize, QTimer, QVariantAnimation
from PySide6.QtGui import QAction, QActionGroup, QGuiApplication, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QMenu,
    QMessageBox,
    QSystemTrayIcon,
)

from .backend import APP_NAME, Backend, Settings
from .modes import (
    MODE_LABELS,
    MODE_MENU_ORDER,
    MODES,
    hotkey_text,
)
from .theme import Theme, get_theme, make_tray_icon, mix_theme
from .voice import VoiceTyper
from .ui import motion
from .ui.about import AboutDialog
from .ui.converter import ConverterWindow
from .ui.layout_viewer import LayoutViewerWindow
from .ui.mode_menu import ModeSwitcherPopup
from .ui.pill import PillWindow
from .ui.settings import SettingsWindow


def _clamp_content_pos(
    pos: QPoint,
    content_size: QSize,
    margin_x: int,
    margin_y: int,
    cursor: QPoint | None = None,
    *,
    snap_top: bool = False,
) -> QPoint:
    """Clamp the visible pill surface inside the screen, not the shadow margin.

    The frameless window includes transparent shadow margins. Clamping by the
    content rect lets the visible pill sit flush against the top or sides of the
    screen instead of leaving a margin-sized gap.
    """

    screen = QGuiApplication.screenAt(cursor) if cursor is not None else None
    if screen is None:
        screen = QGuiApplication.screenAt(
            QPoint(
                pos.x() + margin_x + content_size.width() // 2,
                pos.y() + margin_y + content_size.height() // 2,
            )
        )
    if screen is None:
        screen = QGuiApplication.primaryScreen()
    if screen is None:
        return pos
    area = screen.availableGeometry()
    x = pos.x() + margin_x
    y = pos.y() + margin_y
    x = max(area.left(), min(x, area.right() - content_size.width() + 1))
    y = max(area.top(), min(y, area.bottom() - content_size.height() + 1))
    if snap_top and y - area.top() <= 16:
        y = area.top()
    return QPoint(x - margin_x, y - margin_y)


def _center_on_screen(window) -> None:
    screen = QGuiApplication.primaryScreen()
    if screen is None:
        return
    area = screen.availableGeometry()
    frame = window.frameGeometry()
    frame.moveCenter(area.center())
    window.move(frame.topLeft())


class DASKeyboardApp:
    def __init__(
        self,
        app: QApplication,
        *,
        settings_path: str | os.PathLike[str] | None = None,
        enable_tray: bool = True,
    ) -> None:
        self.app = app
        self.backend = Backend(settings_path)
        self.settings_path = self.backend.settings_path
        self.settings: Settings = self.backend.settings
        self.layouts = self.backend.layouts
        self.hotkeys = self.backend.hotkeys
        self.hook = self.backend.hook
        self._startup_enabled = self.backend.startup_enabled
        self.theme: Theme = get_theme(self.settings.appearance)
        self._theme_animation: QVariantAnimation | None = None
        self._cleaned_up = False
        self._tray_icons: dict[tuple[str, str], QIcon] = {}
        self._last_tray_icon: QIcon | None = None
        self._last_app_icon: QIcon | None = None
        self._voice_state = "idle"
        self.last_voice_error: str | None = None
        self.voice = VoiceTyper()

        # Floating pill.
        self.pill = PillWindow(self.theme, self.hook.mode)
        self.pill.menu_requested.connect(self.show_mode_popup)
        self.pill.moved.connect(self._on_pill_moved)
        self.pill.voice_button.clicked.connect(self.toggle_voice_typing)
        self.pill.converter_button.clicked.connect(self.show_converter)
        self.pill.keyboard_button.clicked.connect(self.show_layout_viewer)
        self.pill.settings_button.clicked.connect(self.show_settings)
        self.pill.tray_button.clicked.connect(self.minimize_to_tray)
        self.pill.close_button.clicked.connect(self.handle_close)
        self._place_pill_initial()

        # Material 3 mode menu popup.
        self.popup = ModeSwitcherPopup(self.theme)
        self.popup.mode_selected.connect(self.set_mode)
        self.popup.layout_viewer_requested.connect(self.show_layout_viewer)
        self.popup.converter_requested.connect(self.show_converter)
        self.popup.set_state(self.hook.mode)

        # Tool windows are created lazily and reused.
        self.converter_window: ConverterWindow | None = None
        self.layout_viewer_window: LayoutViewerWindow | None = None
        self.settings_window: SettingsWindow | None = None

        # System tray and native tray context menu.
        self.tray: QSystemTrayIcon | None = None
        self.tray_menu: QMenu | None = None
        self._tray_mode_actions: dict[str, QAction] = {}
        self._tray_group: QActionGroup | None = None
        if enable_tray and QSystemTrayIcon.isSystemTrayAvailable():
            self._setup_tray()

        self._save_timer = QTimer(self.app)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(260)
        self._save_timer.timeout.connect(self._flush_save)

        self._event_timer = QTimer(self.app)
        self._event_timer.setInterval(30)
        self._event_timer.timeout.connect(self._drain_hook_events)
        self._event_timer.start()  # also drains voice events

        self._sync_all(update_windows=False)
        self.pill.show()
        self.pill.ensure_topmost()
        self.app.aboutToQuit.connect(self.shutdown)

    # ------------------------------------------------------------------
    # Startup / shutdown
    # ------------------------------------------------------------------
    def start(self) -> None:
        try:
            self.backend.start_hook()
        except Exception:
            self.shutdown()
            raise

    def shutdown(self) -> None:
        if self._cleaned_up:
            return
        self._cleaned_up = True
        try:
            if self._theme_animation is not None:
                self._theme_animation.stop()
                self._theme_animation = None
            self._event_timer.stop()
            self.voice.close()
            if self._save_timer.isActive():
                self._save_timer.stop()
                self._flush_save()
        except Exception:
            pass
        for window in (
            self.popup,
            self.pill,
            self.converter_window,
            self.layout_viewer_window,
            self.settings_window,
        ):
            if window is not None:
                try:
                    hide_now = getattr(window, "hide_immediately", None)
                    if hide_now is not None:
                        hide_now()
                    else:
                        window.hide()
                except Exception:
                    pass
        if self.tray is not None:
            self.tray.hide()
        try:
            self.backend.stop_hook()
        except Exception:
            pass

    def quit(self) -> None:
        self.shutdown()
        self.app.quit()

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def _schedule_save(self) -> None:
        self._save_timer.start()

    def _flush_save(self) -> None:
        try:
            self.backend.save()
        except OSError as exc:
            print(f"[{APP_NAME}] Could not save settings: {exc}", file=sys.stderr)

    # ------------------------------------------------------------------
    # Placement
    # ------------------------------------------------------------------
    def _pill_content_size(self) -> QSize:
        return QSize(self.pill.PILL_W, self.pill.PILL_H)

    def _clamp_pill_pos(self, pos: QPoint, *, snap_top: bool = False) -> QPoint:
        return _clamp_content_pos(
            pos,
            self._pill_content_size(),
            self.pill.MARGIN_X,
            self.pill.MARGIN_TOP,
            snap_top=snap_top,
        )

    def _default_pill_position(self) -> QPoint:
        content_size = self._pill_content_size()
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return QPoint(24, 24)
        area = screen.availableGeometry()
        content_x = area.x() + area.width() - content_size.width() - 16
        content_y = area.y()
        return QPoint(
            content_x - self.pill.MARGIN_X,
            content_y - self.pill.MARGIN_TOP,
        )

    def _place_pill_initial(self) -> None:
        if self.settings.pill_x is not None and self.settings.pill_y is not None:
            pos = QPoint(self.settings.pill_x, self.settings.pill_y)
        else:
            pos = self._default_pill_position()
        self.pill.move(self._clamp_pill_pos(pos, snap_top=True))

    def _on_pill_moved(self, pos: QPoint) -> None:
        clamped = self._clamp_pill_pos(pos, snap_top=True)
        if self.pill.pos() != clamped:
            self.pill.move(clamped)
        self.settings.pill_x, self.settings.pill_y = clamped.x(), clamped.y()
        self._schedule_save()

    # ------------------------------------------------------------------
    # Mode and appearance
    # ------------------------------------------------------------------
    def _drain_hook_events(self) -> None:
        latest_mode, voice_toggle, actions = self.backend.drain_hook_events()
        if voice_toggle:
            self.toggle_voice_typing()
        for action in actions:
            if action == "converter":
                self.show_converter()
            elif action == "viewer":
                self.show_layout_viewer()
            elif action == "settings":
                self.show_settings()
        if latest_mode is not None and latest_mode != self.pill.mode():
            self._apply_mode_ui(latest_mode, save=True)
        self._drain_voice_events()

    # ------------------------------------------------------------------
    # Voice typing (offline TinyASR Bengali)
    # ------------------------------------------------------------------
    def toggle_voice_typing(self) -> None:
        if self._voice_state == "transcribing":
            return
        if self._voice_state == "recording":
            if self.voice.stop():
                self._set_voice_state("transcribing")
            return
        if self.voice.start():
            self._set_voice_state("recording")

    def _set_voice_state(self, state: str) -> None:
        self._voice_state = state
        button = self.pill.voice_button
        if state == "recording":
            button.set_icon("stop", "Stop Voice Typing")
            button.set_tonal(True)
        elif state == "transcribing":
            button.set_icon("hourglass", "Transcribing voice...")
            button.set_tonal(True)
        else:
            button.set_icon("mic", "Start Voice Typing (Bengali)")
            button.set_tonal(False)
        self._update_tray()

    def _drain_voice_events(self) -> None:
        while True:
            try:
                kind, value = self.voice.events.get_nowait()
            except queue.Empty:
                break
            if kind == "state":
                self._set_voice_state(str(value))
            elif kind == "text":
                text = str(value).strip()
                if text:
                    self.hook.type_text(text)
            elif kind == "error":
                self._on_voice_error(str(value))

    def _on_voice_error(self, message: str) -> None:
        self.last_voice_error = message
        if self.tray is not None:
            self.tray.showMessage(
                APP_NAME,
                message,
                QSystemTrayIcon.MessageIcon.Warning,
                5000,
            )
        else:
            print(f"[{APP_NAME}] {message}", file=sys.stderr)

    def _apply_mode_ui(self, mode: str, *, save: bool) -> None:
        self.pill.set_mode(mode)
        self.pill.move(self._clamp_pill_pos(self.pill.pos()))
        self.popup.set_state(mode)
        if save:
            self.settings.mode = mode
            self._schedule_save()
        self._update_tray()

    def set_mode(self, mode: str) -> None:
        if not self.backend.set_mode(mode):
            return
        self.popup.hide()
        self._drain_hook_events()
        if self.pill.mode() != mode:
            self._apply_mode_ui(mode, save=True)

    def _apply_theme(self, theme: Theme, *, final: bool) -> None:
        self.theme = theme
        self.pill.set_theme(theme)
        self.popup.set_theme(theme)
        if self.converter_window is not None and (
            final or self.converter_window.isVisible()
        ):
            self.converter_window.set_theme(theme)
        if self.layout_viewer_window is not None and (
            final or self.layout_viewer_window.isVisible()
        ):
            self.layout_viewer_window.set_theme(theme)
        if self.settings_window is not None and (
            final or self.settings_window.isVisible()
        ):
            self.settings_window.set_theme(theme)
        if final:
            self._tray_icons.clear()
            self._update_tray_menu_theme()
            self._update_tray()
            if self.settings_window is not None:
                self.settings_window.set_state(
                    self.settings, self.hotkeys, self._startup_enabled
                )

    def _finish_appearance(self, target: Theme) -> None:
        self._theme_animation = None
        self._apply_theme(target, final=True)
        self._schedule_save()

    def set_appearance(self, key: str) -> None:
        if key not in ("light", "dark"):
            return
        target = get_theme(key)
        if (
            key == self.settings.appearance
            and self._theme_animation is None
            and self.theme.key == key
        ):
            if self.settings_window is not None:
                self.settings_window.set_state(
                    self.settings, self.hotkeys, self._startup_enabled
                )
            return
        self.settings.appearance = key
        if self.settings_window is not None:
            self.settings_window.appearance_segment.set_current(key)
        if self._theme_animation is not None:
            self._theme_animation.stop()
            self._theme_animation.deleteLater()
            self._theme_animation = None
        start_theme = self.theme
        animation = QVariantAnimation(self.app)
        animation.setStartValue(0.0)
        animation.setEndValue(1.0)
        motion.configure_animation(
            animation,
            motion.THEME_DURATION,
            motion.EASE_STANDARD,
            reduced_fade=True,
        )
        animation.valueChanged.connect(
            lambda value, a=start_theme, b=target: self._apply_theme(
                mix_theme(a, b, float(value)), final=False
            )
        )
        animation.finished.connect(lambda b=target: self._finish_appearance(b))
        self._theme_animation = animation
        animation.start()

    def set_hotkeys(
        self,
        classic: str,
        unicode: str,
        english: str,
        voice: str,
        converter: str,
        viewer: str,
        settings_key: str,
    ) -> bool:
        if not self.backend.set_hotkeys(
            classic, unicode, english, voice, converter, viewer, settings_key
        ):
            return False
        self._update_tray()
        self._schedule_save()
        return True

    def _on_hotkeys_changed(
        self,
        classic: str,
        unicode: str,
        english: str,
        voice: str,
        converter: str,
        viewer: str,
        settings_key: str,
    ) -> None:
        if not self.set_hotkeys(
            classic, unicode, english, voice, converter, viewer, settings_key
        ):
            QMessageBox.warning(
                self.settings_window,
                APP_NAME,
                "Hotkeys must be valid, non-conflicting keys.",
            )
            if self.settings_window is not None:
                self.settings_window.set_hotkeys(self.hotkeys)

    # ------------------------------------------------------------------
    # Tray and close ergonomics
    # ------------------------------------------------------------------
    def _tray_icon(self, mode: str) -> QIcon:
        key = (mode, self.theme.key)
        icon = self._tray_icons.get(key)
        if icon is None:
            icon = make_tray_icon(mode, self.theme)
            self._tray_icons[key] = icon
        return icon

    def _setup_tray(self) -> None:
        self.tray = QSystemTrayIcon(self._tray_icon(self.hook.mode), self.app)
        self.tray_menu = QMenu()
        self._tray_group = QActionGroup(self.tray_menu)
        self._tray_group.setExclusive(True)
        for mode in MODE_MENU_ORDER:
            action = QAction(MODE_LABELS[mode], self.tray_menu)
            action.setCheckable(True)
            action.triggered.connect(lambda checked=False, m=mode: self.set_mode(m))
            self._tray_group.addAction(action)
            self.tray_menu.addAction(action)
            self._tray_mode_actions[mode] = action
        self.tray_menu.addSeparator()
        self.tray_show_action = self.tray_menu.addAction("Show Pill")
        self.tray_show_action.triggered.connect(self.restore_pill)
        self.tray_converter_action = self.tray_menu.addAction("Classic to Unicode Converter")
        self.tray_converter_action.triggered.connect(self.show_converter)
        self.tray_viewer_action = self.tray_menu.addAction("Virtual Layout Viewer")
        self.tray_viewer_action.triggered.connect(self.show_layout_viewer)
        self.tray_settings_action = self.tray_menu.addAction("Settings...")
        self.tray_settings_action.triggered.connect(self.show_settings)
        self.tray_menu.addSeparator()
        self.tray_exit_action = self.tray_menu.addAction(f"Exit {APP_NAME}")
        self.tray_exit_action.triggered.connect(self.quit)
        self.tray.setContextMenu(self.tray_menu)
        self.tray.activated.connect(self._on_tray_activated)
        self._update_tray_menu_theme()
        self.tray.show()

    def _update_tray_menu_theme(self) -> None:
        if self.tray_menu is None:
            return
        t = self.theme
        for mode in MODES:
            action = self._tray_mode_actions.get(mode)
            if action is not None:
                action.setIcon(self._tray_icon(mode))
        self.tray_menu.setStyleSheet(
            f"""
            QMenu {{
                background-color: {t.surface_container.name()};
                color: {t.on_surface.name()};
                border: none;
                padding: 8px;
            }}
            QMenu::item {{ padding: 14px 24px 14px 12px; border-radius: 4px; }}
            QMenu::item:selected {{
                background-color: {t.secondary_container.name()};
                color: {t.on_secondary_container.name()};
            }}
            QMenu::separator {{ height: 1px; background: {t.outline_variant.name()}; margin: 8px 12px; }}
            """
        )

    def _update_tray(self) -> None:
        mode = self.hook.mode
        tooltip = f"{APP_NAME} | {MODE_LABELS[mode]}"
        if mode in ("classic", "unicode"):
            letter = self.hotkeys.get(mode, "")
            if letter:
                tooltip += f" | {hotkey_text(letter)}"
        if self._voice_state == "recording":
            tooltip += " | Voice: Recording"
        elif self._voice_state == "transcribing":
            tooltip += " | Voice: Transcribing"
        icon = self._tray_icon(mode)
        if self.tray is not None:
            if icon is not self._last_tray_icon:
                self.tray.setIcon(icon)
                self._last_tray_icon = icon
            self.tray.setToolTip(tooltip)
        if self._tray_mode_actions:
            for key, action in self._tray_mode_actions.items():
                action.setChecked(key == mode)
        if icon is not self._last_app_icon:
            self.app.setWindowIcon(icon)
            self._last_app_icon = icon

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.restore_pill()

    def minimize_to_tray(self) -> None:
        """Hide the floating pill into the system tray."""

        self.popup.hide()
        self.pill.hide()

    def restore_pill(self) -> None:
        self.pill.move(self._clamp_pill_pos(self.pill.pos(), snap_top=True))
        self.pill.show()

    def handle_close(self) -> None:
        """The close button always exits the application completely."""

        self.quit()

    def show_mode_popup(self) -> None:
        if not self.pill.isVisible():
            return
        offset = self.pill.CONTENT_Y + self.pill.PILL_H
        anchor = self.pill.mapToGlobal(QPoint(self.pill.BADGE_X, offset + 4))
        self.popup.set_state(self.hook.mode)
        self.popup.adjustSize()
        self.popup.show_at(anchor)

    # ------------------------------------------------------------------
    # Tool windows
    # ------------------------------------------------------------------
    def _present_window(self, window) -> None:
        if window.isMinimized():
            window.showNormal()
        window.show()
        window.raise_()
        window.activateWindow()
        if hasattr(window, "focus_first"):
            window.focus_first()

    def show_converter(self) -> None:
        self.popup.hide()
        if self.converter_window is None:
            self.converter_window = ConverterWindow(
                self.theme, docx_choice=self.settings.docx_choice
            )
            self.converter_window.docx_choice_changed.connect(
                self._on_docx_choice_changed
            )
            _center_on_screen(self.converter_window)
        else:
            self.converter_window.set_theme(self.theme)
            self.converter_window.set_docx_choice(self.settings.docx_choice)
        self._present_window(self.converter_window)

    def _on_docx_choice_changed(self, choice: str) -> None:
        self.settings.docx_choice = choice if choice in ("odt", "docx") else ""
        self._schedule_save()

    def show_layout_viewer(self) -> None:
        self.popup.hide()
        mode = self.hook.mode if self.hook.mode in ("classic", "unicode") else "unicode"
        if self.layout_viewer_window is None:
            self.layout_viewer_window = LayoutViewerWindow(self.theme, self.layouts, mode)
            _center_on_screen(self.layout_viewer_window)
        else:
            self.layout_viewer_window.set_theme(self.theme)
            self.layout_viewer_window.set_view_mode(mode)
        self._present_window(self.layout_viewer_window)

    def show_settings(self) -> None:
        self.popup.hide()
        if self.settings_window is None:
            self.settings_window = SettingsWindow(
                self.theme,
                self.settings,
                self.hotkeys,
                self._startup_enabled,
            )
            _center_on_screen(self.settings_window)
            sw = self.settings_window
            sw.launch_on_startup_changed.connect(self._on_launch_on_startup_changed)
            sw.hotkeys_changed.connect(self._on_hotkeys_changed)
            sw.appearance_changed.connect(self.set_appearance)
            sw.about_requested.connect(self._show_about)
        else:
            self.settings_window.set_theme(self.theme)
            self.settings_window.set_state(self.settings, self.hotkeys, self._startup_enabled)
        self._present_window(self.settings_window)

    def _on_launch_on_startup_changed(self, enabled: bool) -> None:
        error = self.backend.set_autostart(bool(enabled))
        self._startup_enabled = self.backend.startup_enabled
        if error:
            QMessageBox.warning(
                self.settings_window,
                APP_NAME,
                f"Could not update startup setting:\n{error}",
            )
        if self.settings_window is not None:
            self.settings_window.set_startup(self._startup_enabled)

    def _show_about(self) -> None:
        if self.settings_window is None:
            return
        self.about_dialog = AboutDialog(self.theme, self.settings_window)
        self.about_dialog.show()

    def _sync_all(self, *, update_windows: bool = True) -> None:
        mode = self.hook.mode
        self.pill.set_mode(mode)
        self.popup.set_state(mode)
        self._update_tray()
        if update_windows and self.settings_window is not None:
            self.settings_window.set_state(self.settings, self.hotkeys, self._startup_enabled)
