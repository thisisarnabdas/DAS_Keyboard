# SPDX-License-Identifier: AGPL-3.0-or-later
"""Material 3 mode menu popup for the floating toolbar."""

from __future__ import annotations

from PySide6.QtCore import (
    QPoint,
    QPropertyAnimation,
    QRectF,
    Qt,
    Signal,
)
from PySide6.QtGui import (
    QGuiApplication,
    QKeyEvent,
    QMouseEvent,
    QPainter,
)
from PySide6.QtWidgets import QVBoxLayout, QWidget

from ..modes import MODE_MENU_LABELS, MODE_MENU_ORDER, MODE_TOOLTIPS
from ..theme import (
    SHAPE_EXTRA_SMALL,
    Theme,
    blend,
    bn_font,
    draw_icon,
    m3_font,
    paint_elevation,
    paint_focus_ring,
    paint_surface,
)
from . import motion


class _ModeRow(QWidget):
    clicked = Signal(str)

    def __init__(self, mode: str, theme: Theme, parent=None) -> None:
        super().__init__(parent)
        self._mode = mode
        self._theme = theme
        self._active = False
        self._hover = False
        self._pressed = False
        self._keyboard_focus = False
        self.setFixedHeight(48)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setToolTip(MODE_TOOLTIPS.get(mode, ""))
        self.setAccessibleName(MODE_MENU_LABELS[mode])

    def set_active(self, active: bool) -> None:
        if active != self._active:
            self._active = active
            self.update()

    def set_keyboard_focus(self, focused: bool) -> None:
        if focused != self._keyboard_focus:
            self._keyboard_focus = focused
            self.update()

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.update()

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self._pressed = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._pressed = True
            self.update()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self._pressed:
            self._pressed = False
            inside = self.rect().contains(event.position().toPoint())
            self.update()
            if inside:
                self.clicked.emit(self._mode)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        theme = self._theme
        rect = QRectF(self.rect())
        radius = SHAPE_EXTRA_SMALL
        base = theme.secondary_container if self._active else theme.surface_container
        content = theme.on_secondary_container if self._active else theme.on_surface

        weight = 0.0
        if self._pressed or self._keyboard_focus:
            weight = 0.10
        elif self._hover:
            weight = 0.08
        fill = blend(base, content, weight) if weight > 0 else base
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(fill)
        painter.drawRoundedRect(rect, radius, radius)

        if self._active:
            draw_icon(
                painter,
                "check",
                QRectF(rect.left() + 12.0, rect.center().y() - 12.0, 24.0, 24.0),
                theme.on_secondary_container,
                2.2,
            )
        text_rect = QRectF(
            rect.left() + 48.0, rect.top(), rect.width() - 60.0, rect.height()
        )
        painter.setFont(bn_font(14, 500))
        painter.setPen(theme.on_secondary_container if self._active else theme.on_surface)
        painter.drawText(
            text_rect,
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            MODE_MENU_LABELS[self._mode],
        )
        if self._keyboard_focus:
            paint_focus_ring(painter, rect.adjusted(1.5, 1.5, -1.5, -1.5), radius, theme)
        painter.end()


class _ToolRow(QWidget):
    clicked = Signal()

    def __init__(self, icon_name: str, label: str, theme: Theme, parent=None) -> None:
        super().__init__(parent)
        self._icon_name = icon_name
        self._label = label
        self._theme = theme
        self._hover = False
        self._pressed = False
        self._keyboard_focus = False
        self.setFixedHeight(48)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setAccessibleName(label)

    def set_keyboard_focus(self, focused: bool) -> None:
        if focused != self._keyboard_focus:
            self._keyboard_focus = focused
            self.update()

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.update()

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self._pressed = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._pressed = True
            self.update()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self._pressed:
            self._pressed = False
            inside = self.rect().contains(event.position().toPoint())
            self.update()
            if inside:
                self.clicked.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        theme = self._theme
        rect = QRectF(self.rect())
        radius = SHAPE_EXTRA_SMALL
        weight = 0.0
        if self._pressed or self._keyboard_focus:
            weight = 0.10
        elif self._hover:
            weight = 0.08
        if weight > 0:
            fill = blend(theme.surface_container, theme.on_surface, weight)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(fill)
            painter.drawRoundedRect(rect, radius, radius)
        draw_icon(
            painter,
            self._icon_name,
            QRectF(rect.left() + 12.0, rect.center().y() - 12.0, 24.0, 24.0),
            theme.on_surface_variant,
            2.0,
        )
        painter.setFont(m3_font("label_large"))
        painter.setPen(theme.on_surface)
        painter.drawText(
            QRectF(rect.left() + 48.0, rect.top(), rect.width() - 60.0, rect.height()),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            self._label,
        )
        if self._keyboard_focus:
            paint_focus_ring(painter, rect.adjusted(1.5, 1.5, -1.5, -1.5), radius, theme)
        painter.end()


class _Separator(QWidget):
    def __init__(self, theme: Theme, parent=None) -> None:
        super().__init__(parent)
        self._theme = theme
        self.setFixedHeight(1)

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.fillRect(self.rect(), self._theme.outline_variant)
        painter.end()


class ModeSwitcherPopup(QWidget):
    mode_selected = Signal(str)
    layout_viewer_requested = Signal()
    converter_requested = Signal()

    PANEL_W = 280
    MARGIN = 12
    RADIUS = SHAPE_EXTRA_SMALL
    WINDOW_W = PANEL_W + MARGIN * 2

    def __init__(self, theme: Theme, parent=None) -> None:
        super().__init__(parent)
        self._theme = theme
        self._keyboard_index = 0
        self._closing = False
        self._final_pos = QPoint(0, 0)
        self._start_pos = QPoint(0, 0)
        self._open_anim = QPropertyAnimation(self, b"pos", self)
        self._close_anim = QPropertyAnimation(self, b"pos", self)
        self._open_fade_anim = QPropertyAnimation(self, b"windowOpacity", self)
        self._close_fade_anim = QPropertyAnimation(self, b"windowOpacity", self)
        motion.configure_animation(
            self._open_anim,
            motion.MENU_OPEN_DURATION,
            motion.EASE_STANDARD_DECELERATE,
        )
        motion.configure_animation(
            self._close_anim,
            motion.MENU_CLOSE_DURATION,
            motion.EASE_STANDARD_ACCELERATE,
        )
        self._close_anim.finished.connect(self._finish_close)
        self._close_fade_anim.finished.connect(self._finish_close)
        self.setWindowFlags(
            Qt.WindowType.Popup
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.NoDropShadowWindowHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName("Mode menu")
        self.setFixedWidth(self.WINDOW_W)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(
            self.MARGIN + 12, self.MARGIN + 8, self.MARGIN + 12, self.MARGIN + 8
        )
        outer.setSpacing(0)

        self.mode_rows: dict[str, _ModeRow] = {}
        self._rows: list[QWidget] = []
        for mode in MODE_MENU_ORDER:
            row = _ModeRow(mode, theme, self)
            row.clicked.connect(self._choose_mode)
            self.mode_rows[mode] = row
            self._rows.append(row)
            outer.addWidget(row)

        outer.addSpacing(8)
        self.sep1 = _Separator(theme, self)
        outer.addWidget(self.sep1)
        outer.addSpacing(8)

        self.viewer_row = _ToolRow("keyboard", "Virtual Layout Viewer", theme, self)
        self.viewer_row.clicked.connect(lambda: self._choose_tool(self.viewer_row))
        self._rows.append(self.viewer_row)
        outer.addWidget(self.viewer_row)
        self.converter_row = _ToolRow("swap", "Classic to Unicode Converter", theme, self)
        self.converter_row.clicked.connect(lambda: self._choose_tool(self.converter_row))
        self._rows.append(self.converter_row)
        outer.addWidget(self.converter_row)

        self.set_theme(theme)

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        for row in self._rows:
            row.set_theme(theme)
        self.sep1.set_theme(theme)
        self.update()

    def set_state(self, mode: str) -> None:
        for key, row in self.mode_rows.items():
            row.set_active(key == mode)
        self.update()

    def _set_keyboard_index(
        self,
        index: int,
        *,
        focus_popup: bool = True,
        show_focus: bool = True,
    ) -> None:
        if not self._rows:
            return
        self._keyboard_index = index % len(self._rows)
        for row_index, row in enumerate(self._rows):
            row.set_keyboard_focus(
                show_focus and row_index == self._keyboard_index
            )
        if focus_popup:
            self.setFocus(Qt.FocusReason.PopupFocusReason)

    def _activate_current(self) -> None:
        if not self._rows:
            return
        row = self._rows[self._keyboard_index]
        if isinstance(row, _ModeRow):
            self._choose_mode(row._mode)
        else:
            self._choose_tool(row)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        key = event.key()
        if key in (Qt.Key.Key_Down, Qt.Key.Key_Right):
            self._set_keyboard_index(self._keyboard_index + 1)
            event.accept()
            return
        if key in (Qt.Key.Key_Up, Qt.Key.Key_Left):
            self._set_keyboard_index(self._keyboard_index - 1)
            event.accept()
            return
        if key == Qt.Key.Key_Home:
            self._set_keyboard_index(0)
            event.accept()
            return
        if key == Qt.Key.Key_End:
            self._set_keyboard_index(len(self._rows) - 1)
            event.accept()
            return
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self._activate_current()
            event.accept()
            return
        if key == Qt.Key.Key_Escape:
            self.hide()
            event.accept()
            return
        super().keyPressEvent(event)

    def _choose_mode(self, mode: str) -> None:
        self.mode_selected.emit(mode)
        self.hide()

    def _choose_tool(self, row: QWidget) -> None:
        if row is self.viewer_row:
            self.layout_viewer_requested.emit()
        elif row is self.converter_row:
            self.converter_requested.emit()
        self.hide()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        panel = QRectF(self.rect()).adjusted(self.MARGIN, self.MARGIN, -self.MARGIN, -self.MARGIN)
        paint_elevation(painter, panel, self.RADIUS, self._theme, level=2)
        paint_surface(
            painter,
            panel,
            self._theme.surface_container,
            self.RADIUS,
        )
        painter.end()

    def _stop_animations(self) -> None:
        for animation in (
            self._open_anim,
            self._close_anim,
            self._open_fade_anim,
            self._close_fade_anim,
        ):
            animation.stop()

    def _finish_close(self) -> None:
        if not self._closing:
            return
        self._closing = False
        self.setWindowOpacity(1.0)
        super().hide()

    def hide_immediately(self) -> None:
        self._stop_animations()
        self._closing = False
        self.setWindowOpacity(1.0)
        super().hide()

    def hide(self) -> None:  # noqa: N802
        if not self.isVisible():
            super().hide()
            return
        if self._closing:
            return
        self._closing = True
        self._open_anim.stop()
        self._open_fade_anim.stop()
        if motion.animations_enabled():
            motion.configure_animation(
                self._close_anim,
                motion.MENU_CLOSE_DURATION,
                motion.EASE_STANDARD_ACCELERATE,
            )
            self._close_anim.setStartValue(self.pos())
            self._close_anim.setEndValue(self._start_pos)
            self._close_anim.start()
        else:
            motion.configure_animation(
                self._close_fade_anim,
                motion.REDUCED_FADE_DURATION,
                motion.EASE_STANDARD,
                reduced_fade=True,
            )
            self._close_fade_anim.setStartValue(self.windowOpacity())
            self._close_fade_anim.setEndValue(0.0)
            self._close_fade_anim.start()

    def show_at(self, panel_pos: QPoint) -> None:
        """Show the menu with its panel top-left at panel_pos."""

        self.adjustSize()
        screen = (
            QGuiApplication.screenAt(QPoint(panel_pos.x() + 20, panel_pos.y() + 20))
            or QGuiApplication.primaryScreen()
        )
        panel_w = self.width() - self.MARGIN * 2
        panel_h = self.height() - self.MARGIN * 2
        x = panel_pos.x()
        y = panel_pos.y()
        if screen is not None:
            area = screen.availableGeometry()
            x = max(area.left() + 4, min(x, area.right() - panel_w - 4))
            y = max(area.top() + 4, min(y, area.bottom() - panel_h - 4))
        final_pos = QPoint(x - self.MARGIN, y - self.MARGIN)
        start_pos = QPoint(final_pos.x(), final_pos.y() - 4)
        self._stop_animations()
        self._closing = False
        self._final_pos = final_pos
        self._start_pos = start_pos
        if motion.animations_enabled():
            self.setWindowOpacity(1.0)
            self.move(start_pos)
            self.show()
            self.raise_()
            self._set_keyboard_index(0, show_focus=False)
            motion.configure_animation(
                self._open_anim,
                motion.MENU_OPEN_DURATION,
                motion.EASE_STANDARD_DECELERATE,
            )
            self._open_anim.setStartValue(start_pos)
            self._open_anim.setEndValue(final_pos)
            self._open_anim.start()
            return
        self.setWindowOpacity(0.0)
        self.move(final_pos)
        self.show()
        self.raise_()
        self._set_keyboard_index(0, show_focus=False)
        motion.configure_animation(
            self._open_fade_anim,
            motion.REDUCED_FADE_DURATION,
            motion.EASE_STANDARD,
            reduced_fade=True,
        )
        self._open_fade_anim.setStartValue(0.0)
        self._open_fade_anim.setEndValue(1.0)
        self._open_fade_anim.start()
