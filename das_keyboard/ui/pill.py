# SPDX-License-Identifier: AGPL-3.0-or-later
"""Material 3 floating toolbar pill."""

from __future__ import annotations

import ctypes
import sys

from PySide6.QtCore import QPoint, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication, QMouseEvent, QPainter
from PySide6.QtWidgets import QApplication, QWidget

from ..theme import (
    Theme,
    draw_bird_logo,
    paint_elevation,
    paint_surface,
)
from .buttons import IconButton
from .controls import ModeBadge


_WIN32 = None
if sys.platform == "win32":
    _WIN32 = ctypes.WinDLL("user32", use_last_error=True)
    _WIN32.ReleaseCapture.argtypes = []
    _WIN32.ReleaseCapture.restype = ctypes.c_bool
    _WIN32.SendMessageW.argtypes = [
        ctypes.c_void_p,
        ctypes.c_uint,
        ctypes.c_size_t,
        ctypes.c_ssize_t,
    ]
    _WIN32.SendMessageW.restype = ctypes.c_ssize_t
    _WIN32.SetWindowPos.argtypes = [
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_uint,
    ]
    _WIN32.SetWindowPos.restype = ctypes.c_bool


def _clamp_window(pos: QPoint, size: QSize, cursor: QPoint | None = None) -> QPoint:
    screen = QGuiApplication.screenAt(cursor) if cursor is not None else None
    if screen is None:
        screen = QGuiApplication.screenAt(
            QPoint(pos.x() + size.width() // 2, pos.y() + size.height() // 2)
        )
    if screen is None:
        screen = QGuiApplication.primaryScreen()
    if screen is None:
        return pos
    area = screen.availableGeometry()
    x = max(area.left(), min(pos.x(), area.right() - size.width() + 1))
    y = max(area.top(), min(pos.y(), area.bottom() - size.height() + 1))
    return QPoint(x, y)


# ---------------------------------------------------------------------------
# Floating Material 3 toolbar
# ---------------------------------------------------------------------------
class PillWindow(QWidget):
    menu_requested = Signal()
    moved = Signal(QPoint)

    PILL_W = 406
    PILL_H = 46
    MARGIN_X = 12
    MARGIN_TOP = 12
    MARGIN_BOTTOM = 12
    BUTTON_VISUAL = 36
    BUTTON_TARGET = 36
    BUTTON_GAP = 2
    RADIUS = 23.0
    CONTENT_X = MARGIN_X
    CONTENT_Y = MARGIN_TOP
    BADGE_X = MARGIN_X + 43
    BADGE_Y = MARGIN_TOP + (PILL_H - 44) // 2

    def __init__(self, theme: Theme, mode: str = "english", parent=None) -> None:
        super().__init__(parent)
        self._theme = theme
        self._mode = mode
        self._topmost_timer = QTimer(self)
        self._topmost_timer.setInterval(1500)
        self._topmost_timer.timeout.connect(self.ensure_topmost)
        self._press_global: QPoint | None = None
        self._window_start: QPoint | None = None
        self._dragging = False
        self._left_down = False

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setAccessibleName("DAS Keyboard mode toolbar")
        self.setFixedWidth(self.PILL_W + self.MARGIN_X * 2)
        self.setFixedHeight(self._height_for_mode(mode))

        self.badge = ModeBadge(theme, mode, self)
        self.badge.clicked.connect(self.menu_requested.emit)

        self.voice_button = IconButton(
            "mic",
            theme,
            visual_size=self.BUTTON_VISUAL,
            target_size=self.BUTTON_TARGET,
            icon_size=22,
            tooltip="Start Voice Typing (Bengali)",
            focusable=False,
            surface_attr="surface_container",
            parent=self,
        )
        self.converter_button = IconButton(
            "swap",
            theme,
            visual_size=self.BUTTON_VISUAL,
            target_size=self.BUTTON_TARGET,
            icon_size=22,
            tooltip="Classic to Unicode Converter",
            focusable=False,
            surface_attr="surface_container",
            parent=self,
        )
        self.keyboard_button = IconButton(
            "keyboard",
            theme,
            visual_size=self.BUTTON_VISUAL,
            target_size=self.BUTTON_TARGET,
            icon_size=22,
            tooltip="Virtual Layout Viewer",
            focusable=False,
            surface_attr="surface_container",
            parent=self,
        )
        self.settings_button = IconButton(
            "settings",
            theme,
            visual_size=self.BUTTON_VISUAL,
            target_size=self.BUTTON_TARGET,
            icon_size=22,
            tooltip="Settings",
            focusable=False,
            surface_attr="surface_container",
            parent=self,
        )
        self.tray_button = IconButton(
            "minimize",
            theme,
            visual_size=self.BUTTON_VISUAL,
            target_size=self.BUTTON_TARGET,
            icon_size=22,
            tooltip="Minimize to Tray",
            focusable=False,
            surface_attr="surface_container",
            parent=self,
        )
        self.close_button = IconButton(
            "close",
            theme,
            visual_size=self.BUTTON_VISUAL,
            target_size=self.BUTTON_TARGET,
            icon_size=22,
            tooltip="Close",
            focusable=False,
            surface_attr="surface_container",
            parent=self,
        )
        self._buttons = [
            self.voice_button,
            self.converter_button,
            self.keyboard_button,
            self.settings_button,
            self.tray_button,
            self.close_button,
        ]
        self._layout_children()

    # State
    def mode(self) -> str:
        return self._mode

    def content_rect(self) -> QRectF:
        return QRectF(self.CONTENT_X, self.CONTENT_Y, self.PILL_W, self.PILL_H)

    def _height_for_mode(self, mode: str) -> int:
        return self.MARGIN_TOP + self.PILL_H + self.MARGIN_BOTTOM

    def set_mode(self, mode: str) -> None:
        if mode == self._mode:
            return
        self._mode = mode
        self.badge.set_mode(mode)
        self._layout_children()
        self.update()

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.badge.set_theme(theme)
        for button in self._buttons:
            button.set_theme(theme)
        self.update()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self.ensure_topmost()
        self._topmost_timer.start()

    def hideEvent(self, event) -> None:  # noqa: N802
        self._topmost_timer.stop()
        super().hideEvent(event)

    def ensure_topmost(self) -> None:
        """Re-assert topmost z-order without activating or stealing focus."""

        if not self.isVisible():
            return
        if _WIN32 is not None:
            try:
                _WIN32.SetWindowPos(
                    int(self.winId()),
                    ctypes.c_void_p(-1),
                    0,
                    0,
                    0,
                    0,
                    0x0001 | 0x0002 | 0x0010,
                )
                return
            except Exception:
                pass
        self.raise_()

    def _layout_children(self) -> None:
        self.badge.setGeometry(self.BADGE_X, self.BADGE_Y, self.badge.width(), self.badge.height())
        size = self.BUTTON_TARGET
        gap = self.BUTTON_GAP
        y = self.CONTENT_Y + (self.PILL_H - size) // 2
        right = self.CONTENT_X + self.PILL_W - 4
        for index, button in enumerate(reversed(self._buttons)):
            button.move(right - size - index * (size + gap), y)

    # Painting
    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        theme = self._theme
        content = self.content_rect()

        paint_elevation(painter, content, self.RADIUS, theme, level=3)
        paint_surface(
            painter,
            content,
            theme.surface_container,
            self.RADIUS,
        )

        # Drag handle (six-dot grip).
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(theme.on_surface_variant)
        hx = content.left() + 8.0
        hy = content.center().y()
        for dx in (-2.6, 2.2):
            for dy in (-4.2, 0.0, 4.2):
                painter.drawEllipse(QPointF(hx + dx, hy + dy), 1.15, 1.15)

        # Supplied bird mark.
        bird_rect = QRectF(content.left() + 15.0, content.center().y() - 11.0, 22.0, 22.0)
        draw_bird_logo(painter, bird_rect)
        painter.end()

    # Native dragging and click
    def _start_native_drag(self) -> bool:
        """Hand dragging to the native Windows move loop for fast movement."""

        if _WIN32 is None:
            return False
        try:
            _WIN32.ReleaseCapture()
            _WIN32.SendMessageW(int(self.winId()), 0x00A1, 2, 0)
            self._left_down = False
            self._dragging = False
            self._press_global = None
            self._window_start = None
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            self.moved.emit(QPoint(self.pos()))
            return True
        except Exception:
            self._left_down = False
            self._dragging = False
            self._press_global = None
            self._window_start = None
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            return False

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._left_down = True
            self._dragging = False
            self._press_global = event.globalPosition().toPoint()
            self._window_start = self.pos()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if not self._left_down or self._window_start is None or self._press_global is None:
            return
        if not (event.buttons() & Qt.MouseButton.LeftButton):
            return
        delta = event.globalPosition().toPoint() - self._press_global
        if not self._dragging:
            if delta.manhattanLength() < QApplication.startDragDistance():
                return
            self._dragging = True
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            if self._start_native_drag():
                event.accept()
                return
        if self._dragging:
            target = _clamp_window(
                self._window_start + delta,
                self.size(),
                event.globalPosition().toPoint(),
            )
            self.move(target)
            event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self._left_down:
            self._left_down = False
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            if self._dragging:
                self._dragging = False
                self.moved.emit(QPoint(self.pos()))
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        event.accept()


# ---------------------------------------------------------------------------
# Material 3 mode menu
# ---------------------------------------------------------------------------
