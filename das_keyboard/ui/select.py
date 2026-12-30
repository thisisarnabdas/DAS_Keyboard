# SPDX-License-Identifier: AGPL-3.0-or-later
"""Material 3 exposed dropdown field and single-select menu popup."""

from __future__ import annotations

from PySide6.QtCore import (
    QEvent,
    QPoint,
    QPointF,
    QPropertyAnimation,
    QRect,
    QRectF,
    Qt,
    Signal,
)
from PySide6.QtGui import (
    QFontMetricsF,
    QGuiApplication,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPalette,
    QPen,
)
from PySide6.QtWidgets import QApplication, QComboBox, QListView, QWidget

from ..theme import (
    SHAPE_EXTRA_SMALL,
    Theme,
    blend,
    draw_icon,
    m3_font,
    paint_elevation,
    paint_focus_ring,
    paint_surface,
    ui_font,
)
from . import motion


class M3SelectPopup(QWidget):
    """Material 3 single-select menu attached to an exposed dropdown field."""

    selected_index = Signal(int)
    closing = Signal()
    closed = Signal()

    MARGIN = 16
    ROW_HEIGHT = 48
    PADDING_V = 8
    PADDING_H = 12
    MAX_ROWS = 8
    RADIUS = SHAPE_EXTRA_SMALL

    def __init__(
        self,
        parent,
        theme: Theme,
        labels: list[str],
        current_index: int,
        panel_width: int,
    ) -> None:
        super().__init__(parent)
        self._theme = theme
        self._labels = list(labels)
        self._current = max(0, min(current_index, len(self._labels) - 1))
        self._active = self._current
        self._hover = -1
        self._pressed = -1
        self._scroll_top = 0
        self._keyboard_focus = False
        self._panel_width = max(160, int(panel_width))
        self._panel_pos = QPoint(0, 0)
        self._filter_installed = False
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
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName("Select menu")
        self._panel_height = (
            min(len(self._labels), self.MAX_ROWS) * self.ROW_HEIGHT
            + self.PADDING_V * 2
        )
        self.setFixedSize(
            self._panel_width + self.MARGIN * 2,
            self._panel_height + self.MARGIN * 2,
        )
        self._ensure_visible()

    def _panel_rect(self) -> QRectF:
        return QRectF(
            self.MARGIN,
            self.MARGIN,
            self._panel_width,
            self._panel_height,
        )

    def _row_rect(self, local_index: int) -> QRectF:
        panel = self._panel_rect()
        return QRectF(
            panel.left() + self.PADDING_H,
            panel.top() + self.PADDING_V + local_index * self.ROW_HEIGHT,
            panel.width() - self.PADDING_H * 2,
            self.ROW_HEIGHT,
        )

    def _row_at(self, pos: QPointF) -> int:
        if not self._panel_rect().contains(pos):
            return -1
        panel = self._panel_rect()
        local = int(
            (pos.y() - panel.top() - self.PADDING_V) // self.ROW_HEIGHT
        )
        if local < 0 or local >= min(len(self._labels), self.MAX_ROWS):
            return -1
        index = self._scroll_top + local
        if index >= len(self._labels):
            return -1
        return index if self._row_rect(local).contains(pos) else -1

    def _ensure_visible(self) -> None:
        if self._active < self._scroll_top:
            self._scroll_top = self._active
        elif self._active >= self._scroll_top + self.MAX_ROWS:
            self._scroll_top = self._active - self.MAX_ROWS + 1
        self._scroll_top = max(
            0,
            min(self._scroll_top, max(0, len(self._labels) - self.MAX_ROWS)),
        )

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.update()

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

    def _install_event_filter(self) -> None:
        if self._filter_installed:
            return
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)
            self._filter_installed = True

    def _remove_event_filter(self) -> None:
        if not self._filter_installed:
            return
        app = QApplication.instance()
        if app is not None:
            app.removeEventFilter(self)
        self._filter_installed = False

    def eventFilter(self, watched, event) -> bool:  # noqa: N802
        if not self.isVisible():
            return False
        event_type = event.type()
        if event_type == QEvent.Type.MouseButtonPress and isinstance(
            event, QMouseEvent
        ):
            if self._closing:
                return False
            panel = self._panel_rect()
            top_left = self.mapToGlobal(panel.topLeft().toPoint())
            panel_rect = QRect(top_left, panel.size().toSize())
            if not panel_rect.contains(event.globalPosition().toPoint()):
                self.hide()
        elif event_type == QEvent.Type.KeyPress and isinstance(event, QKeyEvent):
            if event.key() == Qt.Key.Key_Escape:
                if not self._closing:
                    self.hide()
                return True
        elif event_type == QEvent.Type.ApplicationDeactivate:
            if not self._closing:
                self.hide_immediately()
        return False

    def hide_immediately(self) -> None:
        self._stop_animations()
        self._remove_event_filter()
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
        self.closing.emit()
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

    def show_at(self, anchor_rect) -> None:
        panel_w = self._panel_width
        panel_h = self._panel_height
        screen = (
            QGuiApplication.screenAt(anchor_rect.center())
            or QGuiApplication.primaryScreen()
        )
        x = anchor_rect.left()
        y = anchor_rect.bottom() + 4
        if screen is not None:
            area = screen.availableGeometry()
            x = max(area.left() + 4, min(x, area.right() - panel_w - 4))
            if (
                y + panel_h > area.bottom() - 4
                and anchor_rect.top() - 4 - panel_h >= area.top() + 4
            ):
                y = anchor_rect.top() - 4 - panel_h
            y = max(area.top() + 4, min(y, area.bottom() - panel_h - 4))
        self._panel_pos = QPoint(x, y)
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
            self.setFocus(Qt.FocusReason.PopupFocusReason)
            motion.configure_animation(
                self._open_anim,
                motion.MENU_OPEN_DURATION,
                motion.EASE_STANDARD_DECELERATE,
            )
            self._open_anim.setStartValue(start_pos)
            self._open_anim.setEndValue(final_pos)
            self._open_anim.start()
        else:
            self.setWindowOpacity(0.0)
            self.move(final_pos)
            self.show()
            self.raise_()
            self.setFocus(Qt.FocusReason.PopupFocusReason)
            motion.configure_animation(
                self._open_fade_anim,
                motion.REDUCED_FADE_DURATION,
                motion.EASE_STANDARD,
                reduced_fade=True,
            )
            self._open_fade_anim.setStartValue(0.0)
            self._open_fade_anim.setEndValue(1.0)
            self._open_fade_anim.start()
        self._install_event_filter()
        self.update()

    def hideEvent(self, event) -> None:  # noqa: N802
        self._remove_event_filter()
        self.closed.emit()
        super().hideEvent(event)

    def enterEvent(self, event) -> None:  # noqa: N802
        self._update_hover(self._row_at(event.position()))
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._update_hover(-1)
        super().leaveEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        self._update_hover(self._row_at(event.position()))
        super().mouseMoveEvent(event)

    def _update_hover(self, index: int) -> None:
        if index != self._hover or self._keyboard_focus:
            self._hover = index
            if index >= 0:
                self._keyboard_focus = False
            self.update()

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            index = self._row_at(event.position())
            self._pressed = index
            self._hover = index
            self.update()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self._pressed >= 0:
            index = self._row_at(event.position())
            pressed = self._pressed
            self._pressed = -1
            self.update()
            if index == pressed and index >= 0:
                self.selected_index.emit(index)
                self.hide()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def wheelEvent(self, event) -> None:  # noqa: N802
        if len(self._labels) > self.MAX_ROWS:
            delta = event.angleDelta().y()
            if delta:
                step = -1 if delta > 0 else 1
                self._scroll_top = max(
                    0,
                    min(
                        self._scroll_top + step,
                        len(self._labels) - self.MAX_ROWS,
                    ),
                )
                self.update()
            event.accept()
            return
        super().wheelEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        key = event.key()
        count = len(self._labels)
        if key in (Qt.Key.Key_Down, Qt.Key.Key_Right):
            self._keyboard_focus = True
            self._active = (self._active + 1) % count
            self._ensure_visible()
            self.update()
            event.accept()
            return
        if key in (Qt.Key.Key_Up, Qt.Key.Key_Left):
            self._keyboard_focus = True
            self._active = (self._active - 1) % count
            self._ensure_visible()
            self.update()
            event.accept()
            return
        if key == Qt.Key.Key_Home:
            self._keyboard_focus = True
            self._active = 0
            self._ensure_visible()
            self.update()
            event.accept()
            return
        if key == Qt.Key.Key_End:
            self._keyboard_focus = True
            self._active = count - 1
            self._ensure_visible()
            self.update()
            event.accept()
            return
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.selected_index.emit(self._active)
            self.hide()
            event.accept()
            return
        if key == Qt.Key.Key_Escape:
            self.hide()
            event.accept()
            return
        super().keyPressEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        theme = self._theme
        panel = self._panel_rect()
        paint_elevation(painter, panel, self.RADIUS, theme, level=2)
        paint_surface(painter, panel, theme.surface_container, self.RADIUS)
        clip = QPainterPath()
        clip.addRoundedRect(panel, self.RADIUS, self.RADIUS)
        painter.save()
        painter.setClipPath(clip)
        visible = min(len(self._labels), self.MAX_ROWS)
        for local in range(visible):
            index = self._scroll_top + local
            if index >= len(self._labels):
                break
            rect = self._row_rect(local)
            selected = index == self._current
            hovered = index == self._hover
            pressed = index == self._pressed
            base = theme.secondary_container if selected else theme.surface_container
            content = (
                theme.on_secondary_container if selected else theme.on_surface
            )
            weight = 0.0
            if pressed or (self._keyboard_focus and index == self._active):
                weight = 0.10
            elif hovered:
                weight = 0.08
            fill = blend(base, content, weight) if weight > 0 else base
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(fill)
            painter.drawRoundedRect(rect, self.RADIUS, self.RADIUS)
            if selected:
                draw_icon(
                    painter,
                    "check",
                    QRectF(rect.left() + 12.0, rect.center().y() - 12.0, 24.0, 24.0),
                    theme.on_secondary_container,
                    2.2,
                )
            painter.setFont(ui_font(14, 500))
            painter.setPen(content)
            painter.drawText(
                QRectF(
                    rect.left() + 48.0,
                    rect.top(),
                    rect.width() - 60.0,
                    rect.height(),
                ),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                self._labels[index],
            )
            if self._keyboard_focus and index == self._active:
                paint_focus_ring(
                    painter,
                    rect.adjusted(1.5, 1.5, -1.5, -1.5),
                    self.RADIUS,
                    theme,
                )
        if len(self._labels) > self.MAX_ROWS:
            track = QRectF(
                panel.right() - 7.0,
                panel.top() + self.PADDING_V,
                3.0,
                panel.height() - self.PADDING_V * 2,
            )
            thumb_h = max(
                24.0, track.height() * self.MAX_ROWS / len(self._labels)
            )
            max_scroll = max(1, len(self._labels) - self.MAX_ROWS)
            thumb_y = track.top() + (
                (track.height() - thumb_h) * self._scroll_top / max_scroll
            )
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(theme.outline_variant)
            painter.drawRoundedRect(
                QRectF(track.left(), thumb_y, track.width(), thumb_h),
                1.5,
                1.5,
            )
        painter.restore()
        painter.end()


class M3ComboBox(QComboBox):
    """Outlined Material 3 exposed dropdown field with a menu popup."""

    HEIGHT = 56
    LABEL_HEIGHT = 64

    def __init__(self, theme: Theme, parent=None, *, label: str = "") -> None:
        super().__init__(parent)
        self._theme = theme
        self._label = label
        self._hover = False
        self._open = False
        self._popup: M3SelectPopup | None = None
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setFixedHeight(self.LABEL_HEIGHT if label else self.HEIGHT)
        self.setView(QListView(self))
        self.setMaxVisibleItems(self.MAX_VISIBLE_ITEMS)
        if label:
            self.setAccessibleName(label)
        self.set_theme(theme)

    MAX_VISIBLE_ITEMS = 8

    def _set_popup_palette(self, palette: QPalette, theme: Theme) -> None:
        palette.setColor(QPalette.ColorRole.Base, theme.surface_container)
        palette.setColor(QPalette.ColorRole.Window, theme.surface_container)
        palette.setColor(QPalette.ColorRole.Text, theme.on_surface)
        palette.setColor(QPalette.ColorRole.WindowText, theme.on_surface)
        palette.setColor(QPalette.ColorRole.Highlight, theme.secondary_container)
        palette.setColor(QPalette.ColorRole.HighlightedText, theme.on_secondary_container)

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        view = self.view()
        palette = view.palette()
        self._set_popup_palette(palette, theme)
        view.setPalette(palette)
        view.viewport().setPalette(palette)
        view.viewport().update()
        if self._popup is not None:
            self._popup.set_theme(theme)
        self.update()

    def showPopup(self) -> None:  # noqa: N802
        if self.count() == 0 or not self.isEnabled():
            return
        if self._popup is not None:
            old_popup = self._popup
            self._popup = None
            old_popup.hide_immediately()
            old_popup.deleteLater()
        labels = [self.itemText(i) for i in range(self.count())]
        panel_width = max(self.width(), 160)
        popup = M3SelectPopup(
            self,
            self._theme,
            labels,
            self.currentIndex(),
            panel_width,
        )
        popup.selected_index.connect(self._select_popup_index)
        popup.closing.connect(self._on_popup_closing)
        popup.closed.connect(lambda p=popup: self._on_popup_closed(p))
        self._popup = popup
        self._open = True
        self.update()
        anchor = QRect(self.mapToGlobal(QPoint(0, 0)), self.size())
        popup.show_at(anchor)

    def hidePopup(self) -> None:  # noqa: N802
        self._open = False
        self.update()
        if self._popup is not None:
            self._popup.hide()

    def _select_popup_index(self, index: int) -> None:
        if 0 <= index < self.count():
            self.setCurrentIndex(index)
        self.hidePopup()
        self.setFocus(Qt.FocusReason.PopupFocusReason)
        self.update()

    def _on_popup_closing(self) -> None:
        self._open = False
        self.update()

    def _on_popup_closed(self, popup=None) -> None:
        if popup is not None and popup is not self._popup:
            popup.deleteLater()
            return
        self._open = False
        closed_popup = self._popup
        self._popup = None
        if closed_popup is not None:
            closed_popup.deleteLater()
        self.update()

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.isEnabled():
            self.setFocus(Qt.FocusReason.MouseFocusReason)
            if self._open or self._popup is not None:
                self.hidePopup()
            else:
                self.showPopup()
            event.accept()
            return
        super().mousePressEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        key = event.key()
        if key in (
            Qt.Key.Key_Down,
            Qt.Key.Key_Up,
            Qt.Key.Key_Space,
            Qt.Key.Key_Return,
            Qt.Key.Key_Enter,
        ):
            self.showPopup()
            event.accept()
            return
        if key == Qt.Key.Key_Escape and self._open:
            self.hidePopup()
            event.accept()
            return
        super().keyPressEvent(event)

    def wheelEvent(self, event) -> None:  # noqa: N802
        event.accept()

    def focusInEvent(self, event) -> None:  # noqa: N802
        super().focusInEvent(event)
        self.update()

    def focusOutEvent(self, event) -> None:  # noqa: N802
        super().focusOutEvent(event)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        theme = self._theme
        focused = self.hasFocus() or self._open
        radius = SHAPE_EXTRA_SMALL
        top = 8.0 if self._label else 0.5
        if focused:
            rect = QRectF(
                1.5,
                top + 1.0 if self._label else 1.5,
                self.width() - 3.0,
                self.height() - top - (2.5 if self._label else 3.0),
            )
            pen = QPen(theme.primary, 3.0)
        else:
            rect = QRectF(
                0.5,
                top,
                self.width() - 1.0,
                self.height() - top - 0.5,
            )
            pen = QPen(
                theme.outline if self._hover else theme.outline_variant,
                1.0,
            )
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(pen)
        painter.drawRoundedRect(rect, radius, radius)

        if self._label:
            label_font = m3_font("label_medium")
            metrics = QFontMetricsF(label_font)
            text_w = metrics.horizontalAdvance(self._label)
            box = QRectF(12.0, 0.0, text_w + 8.0, 16.0)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(theme.surface_container_high)
            painter.drawRect(box)
            painter.setFont(label_font)
            painter.setPen(theme.primary if focused else theme.on_surface_variant)
            painter.drawText(
                box.adjusted(4.0, 0.0, 0.0, 0.0),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                self._label,
            )

        content_top = top
        painter.setFont(m3_font("body_large"))
        painter.setPen(theme.on_surface)
        painter.drawText(
            QRectF(
                rect.left() + 16.0,
                content_top,
                rect.width() - 72.0,
                rect.bottom() - content_top,
            ),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            self.currentText(),
        )
        center_y = (rect.top() + rect.bottom()) / 2.0
        draw_icon(
            painter,
            "chevron_up" if self._open else "chevron_down",
            QRectF(rect.right() - 16.0 - 24.0, center_y - 12.0, 24.0, 24.0),
            theme.primary if focused else theme.on_surface_variant,
            2.0,
        )
        painter.end()
