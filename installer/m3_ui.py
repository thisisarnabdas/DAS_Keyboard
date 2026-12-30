# SPDX-License-Identifier: AGPL-3.0-or-later
"""Shared Material 3 widgets and animated windows for setup and uninstaller."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import (
    Property,
    QEvent,
    QPoint,
    QPropertyAnimation,
    QRectF,
    Qt,
    QVariantAnimation,
)
from PySide6.QtGui import (
    QColor,
    QFontMetricsF,
    QGuiApplication,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QPalette,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QDialog,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from das_keyboard.theme import (
    SHAPE_EXTRA_LARGE,
    SHAPE_EXTRA_SMALL,
    Theme,
    blend,
    draw_bird_logo,
    draw_icon,
    get_theme,
    m3_font,
    paint_elevation,
    paint_focus_ring,
    paint_surface,
)
from das_keyboard.ui import motion

SHADOW_MARGIN = 20
PANEL_RADIUS = SHAPE_EXTRA_LARGE
HEADER_HEIGHT = 104


def installer_theme() -> Theme:
    return get_theme("light")


def bundle_asset(name: str) -> Path:
    if getattr(sys, "frozen", False) and getattr(sys, "_MEIPASS", None):
        base = Path(sys._MEIPASS)
    else:
        base = Path(__file__).resolve().parent.parent
    return base / "assets" / name


def set_label_color(label: QLabel, color: QColor) -> None:
    palette = label.palette()
    if palette.color(QPalette.ColorRole.WindowText) == color:
        return
    palette.setColor(QPalette.ColorRole.WindowText, color)
    palette.setColor(QPalette.ColorRole.Text, color)
    label.setPalette(palette)


def make_label(
    text: str,
    theme: Theme,
    role: str = "body_medium",
    color: QColor | None = None,
    *,
    wrap: bool = False,
    mouse_transparent: bool = True,
) -> QLabel:
    label = QLabel(text)
    label.setFont(m3_font(role))
    set_label_color(label, color or theme.on_surface)
    label.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
    if wrap:
        label.setWordWrap(True)
    if mouse_transparent:
        label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
    return label


def center_window(window: QWidget, parent: QWidget | None = None) -> None:
    screen = (
        QGuiApplication.screenAt(parent.frameGeometry().center())
        if parent is not None
        else None
    ) or QGuiApplication.primaryScreen()
    if screen is None:
        return
    area = screen.availableGeometry()
    if parent is not None:
        center = parent.frameGeometry().center()
        x = center.x() - window.width() // 2
        y = center.y() - window.height() // 2
    else:
        x = area.x() + (area.width() - window.width()) // 2
        y = area.y() + (area.height() - window.height()) // 2
    x = max(area.left(), min(x, area.right() - window.width() + 1))
    y = max(area.top(), min(y, area.bottom() - window.height() + 1))
    window.move(x, y)


class M3Button(QAbstractButton):
    """Material 3 filled or text button with animated state layers."""

    def __init__(
        self,
        text: str,
        theme: Theme,
        variant: str = "filled",
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._theme = theme
        self._variant = variant
        self._hover = 0.0
        self._hover_anim = QPropertyAnimation(self, b"hoverProgress", self)
        motion.configure_animation(
            self._hover_anim,
            motion.HOVER_DURATION,
            motion.EASE_STANDARD_DECELERATE,
            reduced_fade=True,
        )
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setFixedHeight(48)
        self.setText(text)

    def setText(self, text: str) -> None:  # noqa: N802
        super().setText(text)
        if hasattr(self, "_theme"):
            self.setAccessibleName(text)
            metrics = QFontMetricsF(m3_font("label_large"))
            self.setFixedWidth(max(72, int(metrics.horizontalAdvance(text)) + 48))
            self.updateGeometry()
            self.update()

    def _get_hover(self) -> float:
        return self._hover

    def _set_hover(self, value: float) -> None:
        self._hover = max(0.0, min(1.0, float(value)))
        self.update()

    hoverProgress = Property(float, _get_hover, _set_hover)

    def _animate_hover(self, target: float) -> None:
        if not self.isEnabled():
            return
        self._hover_anim.stop()
        motion.configure_animation(
            self._hover_anim,
            motion.HOVER_DURATION,
            motion.EASE_STANDARD_DECELERATE,
            reduced_fade=True,
        )
        self._hover_anim.setStartValue(self._hover)
        self._hover_anim.setEndValue(target)
        self._hover_anim.start()

    def enterEvent(self, event) -> None:  # noqa: N802
        self._animate_hover(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._animate_hover(0.0)
        super().leaveEvent(event)

    def changeEvent(self, event) -> None:  # noqa: N802
        if event.type() == QEvent.Type.EnabledChange and not self.isEnabled():
            self._hover_anim.stop()
            self._hover = 0.0
        super().changeEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        if (
            self.isEnabled()
            and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
            and not event.isAutoRepeat()
        ):
            self.click()
            event.accept()
            return
        super().keyPressEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        theme = self._theme
        rect = QRectF(2.0, 4.0, self.width() - 4.0, 40.0)
        radius = rect.height() / 2.0
        enabled = self.isEnabled()
        filled = self._variant == "filled"
        if filled:
            base = theme.primary if enabled else blend(theme.surface, theme.on_surface, 0.12)
            content = theme.on_primary if enabled else blend(theme.surface, theme.on_surface, 0.38)
            overlay_base = theme.on_primary
        else:
            base = theme.surface
            content = theme.primary if enabled else blend(theme.surface, theme.on_surface, 0.38)
            overlay_base = theme.primary

        focus_weight = (
            0.10 if enabled and (self.isDown() or self.hasFocus()) else 0.0
        )
        hover_weight = 0.08 * self._hover if enabled else 0.0
        layer = base
        if focus_weight > 0.0:
            layer = blend(layer, overlay_base, focus_weight)
        if hover_weight > 0.0:
            layer = blend(layer, overlay_base, hover_weight)
        if filled:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(base)
            painter.drawRoundedRect(rect, radius, radius)
            if focus_weight > 0.0 or hover_weight > 0.0:
                painter.setBrush(layer)
                painter.drawRoundedRect(rect, radius, radius)
        elif focus_weight > 0.0 or hover_weight > 0.0:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(layer)
            painter.drawRoundedRect(rect, radius, radius)
        painter.setFont(m3_font("label_large"))
        painter.setPen(content)
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, self.text())
        painter.end()


class M3IconButton(QAbstractButton):
    """Material 3 standard icon button for window controls."""

    def __init__(
        self,
        icon_name: str,
        tooltip: str,
        theme: Theme,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._icon_name = icon_name
        self._theme = theme
        self._hover = 0.0
        self._hover_anim = QPropertyAnimation(self, b"hoverProgress", self)
        motion.configure_animation(
            self._hover_anim,
            motion.HOVER_DURATION,
            motion.EASE_STANDARD_DECELERATE,
            reduced_fade=True,
        )
        self.setFixedSize(48, 48)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(tooltip)
        self.setAccessibleName(tooltip)

    def _get_hover(self) -> float:
        return self._hover

    def _set_hover(self, value: float) -> None:
        self._hover = max(0.0, min(1.0, float(value)))
        self.update()

    hoverProgress = Property(float, _get_hover, _set_hover)

    def _animate_hover(self, target: float) -> None:
        self._hover_anim.stop()
        motion.configure_animation(
            self._hover_anim,
            motion.HOVER_DURATION,
            motion.EASE_STANDARD_DECELERATE,
            reduced_fade=True,
        )
        self._hover_anim.setStartValue(self._hover)
        self._hover_anim.setEndValue(target)
        self._hover_anim.start()

    def enterEvent(self, event) -> None:  # noqa: N802
        self._animate_hover(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._animate_hover(0.0)
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        theme = self._theme
        rect = QRectF(4.0, 4.0, 40.0, 40.0)
        radius = 20.0
        weight = 0.0
        if self.isDown() or self.hasFocus():
            weight = 0.10
        elif self._hover > 0.001:
            weight = 0.08 * self._hover
        if weight > 0:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(blend(theme.surface_container, theme.on_surface, weight))
            painter.drawRoundedRect(rect, radius, radius)
        if self.hasFocus():
            ring = rect.adjusted(2.0, 2.0, -2.0, -2.0)
            paint_focus_ring(painter, ring, ring.height() / 2.0, theme)
        draw_icon(
            painter,
            self._icon_name,
            QRectF(12.0, 12.0, 24.0, 24.0),
            theme.on_surface_variant,
            2.0,
        )
        painter.end()


class M3CheckBox(QAbstractButton):
    """Material 3 checkbox with animated check mark and state layers."""

    BOX = 18.0

    def __init__(
        self,
        text: str,
        theme: Theme,
        checked: bool = False,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._theme = theme
        self._check = 1.0 if checked else 0.0
        self._hover = 0.0
        self._hover_anim = QPropertyAnimation(self, b"hoverProgress", self)
        self._check_anim = QPropertyAnimation(self, b"checkProgress", self)
        motion.configure_animation(
            self._hover_anim,
            motion.HOVER_DURATION,
            motion.EASE_STANDARD_DECELERATE,
            reduced_fade=True,
        )
        motion.configure_animation(
            self._check_anim,
            motion.SELECTION_DURATION,
            motion.EASE_STANDARD,
        )
        self.setCheckable(True)
        self.setChecked(checked)
        self.setText(text)
        self.setFixedHeight(48)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName(text)
        self.toggled.connect(self._animate_check)

    def setText(self, text: str) -> None:  # noqa: N802
        super().setText(text)
        if hasattr(self, "_theme"):
            self.setAccessibleName(text)
            metrics = QFontMetricsF(m3_font("body_large"))
            self.setMinimumWidth(min(460, int(metrics.horizontalAdvance(text)) + 56))
            self.updateGeometry()

    def _get_hover(self) -> float:
        return self._hover

    def _set_hover(self, value: float) -> None:
        self._hover = max(0.0, min(1.0, float(value)))
        self.update()

    hoverProgress = Property(float, _get_hover, _set_hover)

    def _get_check(self) -> float:
        return self._check

    def _set_check(self, value: float) -> None:
        self._check = max(0.0, min(1.0, float(value)))
        self.update()

    checkProgress = Property(float, _get_check, _set_check)

    def _animate_hover(self, target: float) -> None:
        if not self.isEnabled():
            return
        self._hover_anim.stop()
        motion.configure_animation(
            self._hover_anim,
            motion.HOVER_DURATION,
            motion.EASE_STANDARD_DECELERATE,
            reduced_fade=True,
        )
        self._hover_anim.setStartValue(self._hover)
        self._hover_anim.setEndValue(target)
        self._hover_anim.start()

    def _animate_check(self, checked: bool) -> None:
        self._check_anim.stop()
        target = 1.0 if checked else 0.0
        if not motion.animations_enabled():
            self._set_check(target)
            return
        motion.configure_animation(
            self._check_anim,
            motion.SELECTION_DURATION,
            motion.EASE_STANDARD,
        )
        self._check_anim.setStartValue(self._check)
        self._check_anim.setEndValue(target)
        self._check_anim.start()

    def enterEvent(self, event) -> None:  # noqa: N802
        self._animate_hover(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._animate_hover(0.0)
        super().leaveEvent(event)

    def changeEvent(self, event) -> None:  # noqa: N802
        if event.type() == QEvent.Type.EnabledChange and not self.isEnabled():
            self._hover_anim.stop()
            self._hover = 0.0
        super().changeEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        theme = self._theme
        enabled = self.isEnabled()
        content_center = QPoint(20, self.height() // 2)
        state_rect = QRectF(content_center.x() - 20.0, content_center.y() - 20.0, 40.0, 40.0)
        weight = 0.0
        if enabled:
            if self.isDown() or self.hasFocus():
                weight = 0.10
            elif self._hover > 0.001:
                weight = 0.08 * self._hover
        if weight > 0:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(blend(theme.surface, theme.on_surface, weight))
            painter.drawRoundedRect(state_rect, 20.0, 20.0)
        if enabled and self.hasFocus():
            paint_focus_ring(painter, state_rect.adjusted(2.0, 2.0, -2.0, -2.0), 18.0, theme)
        box = QRectF(
            content_center.x() - self.BOX / 2.0,
            content_center.y() - self.BOX / 2.0,
            self.BOX,
            self.BOX,
        )
        t = self._check
        if not enabled:
            fill = blend(theme.surface, theme.on_surface, 0.12)
            outline = blend(theme.surface, theme.on_surface, 0.38)
            check_color = theme.surface
        else:
            fill = blend(theme.surface, theme.primary, t)
            outline = blend(theme.on_surface_variant, theme.primary, t)
            check_color = theme.on_primary
        painter.setPen(QPen(outline, 2.0))
        painter.setBrush(fill)
        painter.drawRoundedRect(box, SHAPE_EXTRA_SMALL, SHAPE_EXTRA_SMALL)
        if t > 0.001:
            painter.setOpacity(t if enabled else 0.38)
            draw_icon(
                painter,
                "check",
                box.adjusted(1.0, 1.0, -1.0, -1.0),
                check_color,
                2.6,
            )
            painter.setOpacity(1.0)
        painter.setFont(m3_font("body_large"))
        painter.setPen(theme.on_surface if enabled else blend(theme.surface, theme.on_surface, 0.38))
        painter.drawText(
            QRectF(48.0, 0.0, self.width() - 48.0, self.height()),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            self.text(),
        )
        painter.end()


class M3ProgressBar(QWidget):
    """Material 3 linear progress bar with animated determinate and indeterminate modes."""

    def __init__(self, theme: Theme, parent=None) -> None:
        super().__init__(parent)
        self._theme = theme
        self._value = 0.0
        self._phase = 0.0
        self._indeterminate = False
        self.setFixedHeight(4)
        self._anim = QPropertyAnimation(self, b"progress", self)
        self._ind_anim = QVariantAnimation(self)
        self._ind_anim.setStartValue(0.0)
        self._ind_anim.setEndValue(1.0)
        self._ind_anim.setDuration(1500)
        self._ind_anim.setLoopCount(-1)
        self._ind_anim.valueChanged.connect(self._set_phase)

    def _get_progress(self) -> float:
        return self._value

    def _set_progress(self, value: float) -> None:
        self._value = max(0.0, min(100.0, float(value)))
        self.update()

    progress = Property(float, _get_progress, _set_progress)

    def _get_phase(self) -> float:
        return self._phase

    def _set_phase(self, value) -> None:
        self._phase = float(value)
        self.update()

    phase = Property(float, _get_phase, _set_phase)

    def set_value(self, value: float) -> None:
        self._indeterminate = False
        self._ind_anim.stop()
        self._anim.stop()
        target = max(0.0, min(100.0, float(value)))
        if not motion.animations_enabled():
            self._set_progress(target)
            return
        motion.configure_animation(
            self._anim,
            motion.SELECTION_DURATION,
            motion.EASE_STANDARD_DECELERATE,
        )
        self._anim.setStartValue(self._value)
        self._anim.setEndValue(target)
        self._anim.start()

    def set_indeterminate(self, active: bool) -> None:
        self._indeterminate = active
        self._anim.stop()
        self._ind_anim.stop()
        if active:
            if motion.animations_enabled():
                self._ind_anim.start()
            else:
                self._set_progress(50.0)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        theme = self._theme
        rect = QRectF(0.0, 0.0, self.width(), self.height())
        radius = self.height() / 2.0
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(theme.surface_container_highest)
        painter.drawRoundedRect(rect, radius, radius)
        painter.setBrush(theme.primary)
        if self._indeterminate:
            if motion.animations_enabled():
                bar_w = self.width() * 0.38
                x = -bar_w + (self.width() + bar_w) * self._phase
                painter.drawRoundedRect(
                    QRectF(x, 0.0, bar_w, self.height()), radius, radius
                )
            else:
                bar_w = self.width() * 0.4
                painter.drawRoundedRect(
                    QRectF((self.width() - bar_w) / 2.0, 0.0, bar_w, self.height()),
                    radius,
                    radius,
                )
        elif self._value > 0.0:
            bar_w = max(self.height(), self.width() * self._value / 100.0)
            painter.drawRoundedRect(
                QRectF(0.0, 0.0, bar_w, self.height()), radius, radius
            )
        painter.end()


class M3OutlinedField(QWidget):
    """Read-only Material 3 outlined field with a floating label."""

    def __init__(self, label: str, value: str, theme: Theme, parent=None) -> None:
        super().__init__(parent)
        self._theme = theme
        self._label = label
        self._value = value
        self.setFixedHeight(56)
        self.setAccessibleName(label)
        self.setAccessibleDescription(value)
        self.setToolTip(value)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        theme = self._theme
        box = QRectF(0.5, 8.5, self.width() - 1.0, self.height() - 9.0)
        painter.setPen(QPen(theme.outline_variant, 1.0))
        painter.setBrush(theme.surface)
        painter.drawRoundedRect(box, SHAPE_EXTRA_SMALL, SHAPE_EXTRA_SMALL)
        label_font = m3_font("label_medium")
        painter.setFont(label_font)
        metrics = QFontMetricsF(label_font)
        label_w = metrics.horizontalAdvance(self._label)
        label_rect = QRectF(12.0, 0.0, label_w + 8.0, 16.0)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(theme.surface)
        painter.drawRect(label_rect)
        painter.setPen(theme.on_surface_variant)
        painter.drawText(
            label_rect.adjusted(4.0, 0.0, 0.0, 0.0),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            self._label,
        )
        painter.setFont(m3_font("body_large"))
        painter.setPen(theme.on_surface)
        value_font = m3_font("body_large")
        value_metrics = QFontMetricsF(value_font)
        text = value_metrics.elidedText(
            self._value, Qt.TextElideMode.ElideMiddle, int(self.width() - 32)
        )
        painter.drawText(
            QRectF(16.0, 16.0, self.width() - 32.0, self.height() - 16.0),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            text,
        )
        painter.end()


class M3InstallerWindow(QWidget):
    """Frameless Material 3 window with animated enter and exit transitions."""

    def __init__(
        self,
        theme: Theme,
        width: int,
        height: int,
        *,
        heading: str,
        subtitle: str = "",
        show_minimize: bool = True,
    ) -> None:
        super().__init__(None)
        self._theme = theme
        self._heading = heading
        self._subtitle = subtitle
        self._closing = False
        self._closing_done = False
        self._final_pos = QPoint(0, 0)
        self._motion_offset = 0.0
        self._exit_start_pos = QPoint(0, 0)
        self._drag_offset: QPoint | None = None
        self._enter_anim = QVariantAnimation(self)
        self._exit_anim = QVariantAnimation(self)
        self._enter_anim.valueChanged.connect(self._apply_enter)
        self._enter_anim.finished.connect(self._finish_enter)
        self._exit_anim.valueChanged.connect(self._apply_exit)
        self._exit_anim.finished.connect(self._finish_exit)

        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedSize(width, height)
        self.setWindowTitle(heading)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self.close_button = M3IconButton("close", "Close", theme, self)
        self.close_button.clicked.connect(self.request_close)
        self.minimize_button: M3IconButton | None = None
        if show_minimize:
            self.minimize_button = M3IconButton(
                "minimize", "Minimize", theme, self
            )
            self.minimize_button.clicked.connect(self.showMinimized)
        self._place_window_buttons()

        root = QVBoxLayout(self)
        root.setContentsMargins(
            SHADOW_MARGIN + 28,
            SHADOW_MARGIN + HEADER_HEIGHT + 8,
            SHADOW_MARGIN + 28,
            SHADOW_MARGIN + 24,
        )
        root.setSpacing(0)
        self.content_layout = root

    def _place_window_buttons(self) -> None:
        panel_right = self.width() - SHADOW_MARGIN
        y = SHADOW_MARGIN + 8
        self.close_button.move(panel_right - 8 - 48, y)
        if self.minimize_button is not None:
            self.minimize_button.move(panel_right - 8 - 48 - 48, y)

    def header_rect(self) -> QRectF:
        return QRectF(
            SHADOW_MARGIN,
            SHADOW_MARGIN,
            self.width() - SHADOW_MARGIN * 2,
            window_header_height(),
        )

    def allow_close(self) -> bool:
        return True

    def _apply_enter(self, value) -> None:
        progress = max(0.0, min(1.0, float(value)))
        self.setWindowOpacity(progress)
        self.move(
            self._final_pos.x(),
            self._final_pos.y() + int(round(self._motion_offset * (1.0 - progress))),
        )

    def _finish_enter(self) -> None:
        if self._closing:
            return
        self.setWindowOpacity(1.0)
        self.move(self._final_pos)

    def _apply_exit(self, value) -> None:
        progress = max(0.0, min(1.0, float(value)))
        self.setWindowOpacity(progress)
        self.move(
            self._exit_start_pos.x(),
            self._exit_start_pos.y()
            + int(round(self._motion_offset * (1.0 - progress))),
        )

    def _finish_exit(self) -> None:
        if not self._closing:
            return
        self._closing_done = True
        self.close()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self._enter_anim.stop()
        self._exit_anim.stop()
        self._closing = False
        self._closing_done = False
        self._final_pos = self.pos()
        if motion.animations_enabled():
            duration = motion.DIALOG_ENTER_DURATION
            curve = motion.EASE_STANDARD_DECELERATE
            self._motion_offset = 8.0
        else:
            duration = motion.REDUCED_FADE_DURATION
            curve = motion.EASE_STANDARD
            self._motion_offset = 0.0
        motion.configure_animation(
            self._enter_anim, duration, curve, reduced_fade=True
        )
        self._enter_anim.setStartValue(0.0)
        self._enter_anim.setEndValue(1.0)
        self._apply_enter(0.0)
        self._enter_anim.start()

    def request_close(self) -> None:
        if self._closing or not self.allow_close():
            return
        self._closing = True
        self._enter_anim.stop()
        self._exit_start_pos = self.pos()
        if motion.animations_enabled():
            duration = motion.DIALOG_EXIT_DURATION
            curve = motion.EASE_STANDARD_ACCELERATE
            self._motion_offset = 4.0
        else:
            duration = motion.REDUCED_FADE_DURATION
            curve = motion.EASE_STANDARD
            self._motion_offset = 0.0
        motion.configure_animation(
            self._exit_anim, duration, curve, reduced_fade=True
        )
        self._exit_anim.setStartValue(1.0)
        self._exit_anim.setEndValue(0.0)
        self._exit_anim.start()

    def closeEvent(self, event) -> None:  # noqa: N802
        if self._closing_done:
            event.accept()
            return
        event.ignore()
        self.request_close()

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.pos()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if (
            self._drag_offset is not None
            and (event.buttons() & Qt.MouseButton.LeftButton)
        ):
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            self._final_pos = self.pos()
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        self._drag_offset = None
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        theme = self._theme
        panel = QRectF(self.rect()).adjusted(
            SHADOW_MARGIN,
            SHADOW_MARGIN,
            -SHADOW_MARGIN,
            -SHADOW_MARGIN,
        )
        paint_elevation(painter, panel, PANEL_RADIUS, theme, level=3)
        paint_surface(painter, panel, theme.surface, PANEL_RADIUS)
        header = self.header_rect()
        clip = QPainterPath()
        clip.addRoundedRect(panel, PANEL_RADIUS, PANEL_RADIUS)
        painter.save()
        painter.setClipPath(clip)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(theme.surface_container)
        painter.drawRect(header)
        painter.restore()

        draw_bird_logo(
            painter,
            QRectF(panel.left() + 28.0, panel.top() + 26.0, 52.0, 52.0),
        )
        painter.setFont(m3_font("headline_small"))
        painter.setPen(theme.on_surface)
        painter.drawText(
            QRectF(panel.left() + 96.0, panel.top() + 24.0, panel.width() - 220.0, 34.0),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            self._heading,
        )
        if self._subtitle:
            painter.setFont(m3_font("body_medium"))
            painter.setPen(theme.on_surface_variant)
            painter.drawText(
                QRectF(
                    panel.left() + 96.0,
                    panel.top() + 58.0,
                    panel.width() - 220.0,
                    24.0,
                ),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                self._subtitle,
            )
        painter.end()


def window_header_height() -> float:
    return float(HEADER_HEIGHT)


class M3MessageDialog(QDialog):
    """Material 3 error dialog with enter and exit animations."""

    def __init__(
        self,
        parent: QWidget,
        title: str,
        message: str,
        theme: Theme,
        *,
        error: bool = True,
    ) -> None:
        super().__init__(parent)
        self._theme = theme
        self._result = int(QDialog.DialogCode.Accepted)
        self._closing = False
        self._closing_done = False
        self._final_pos = QPoint(0, 0)
        self._motion_offset = 0.0
        self._exit_start_pos = QPoint(0, 0)
        self._enter_anim = QVariantAnimation(self)
        self._exit_anim = QVariantAnimation(self)
        self._enter_anim.valueChanged.connect(self._apply_enter)
        self._enter_anim.finished.connect(self._finish_enter)
        self._exit_anim.valueChanged.connect(self._apply_exit)
        self._exit_anim.finished.connect(self._finish_exit)
        self.setWindowFlags(
            Qt.WindowType.Dialog
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setModal(True)
        self.setFixedSize(480, 360)

        root = QVBoxLayout(self)
        root.setContentsMargins(
            SHADOW_MARGIN + 24,
            SHADOW_MARGIN + 24,
            SHADOW_MARGIN + 24,
            SHADOW_MARGIN + 24,
        )
        root.setSpacing(12)

        icon = QWidget(self)
        icon.setFixedSize(40, 40)
        icon.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

        def paint_icon(event) -> None:
            painter = QPainter(icon)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(theme.error_container)
            painter.drawEllipse(QRectF(0.0, 0.0, 40.0, 40.0))
            if error:
                painter.setFont(m3_font("headline_small"))
                painter.setPen(theme.on_error_container)
                painter.drawText(
                    QRectF(0.0, 0.0, 40.0, 40.0),
                    Qt.AlignmentFlag.AlignCenter,
                    "!",
                )
            else:
                draw_icon(
                    painter,
                    "check",
                    QRectF(10.0, 10.0, 20.0, 20.0),
                    theme.on_error_container,
                    2.4,
                )
            painter.end()

        icon.paintEvent = paint_icon  # type: ignore[method-assign]
        root.addWidget(icon, 0, Qt.AlignmentFlag.AlignLeft)

        self.title_label = make_label(title, theme, "headline_small", theme.on_surface)
        root.addWidget(self.title_label)
        self.message_label = make_label(
            message,
            theme,
            "body_medium",
            theme.on_surface_variant,
            wrap=True,
        )
        root.addWidget(self.message_label, 1)

        action_row = QHBoxLayout()
        action_row.setContentsMargins(0, 0, 0, 0)
        action_row.addStretch(1)
        self.ok_button = M3Button("OK", theme, "filled", self)
        self.ok_button.clicked.connect(self.accept)
        action_row.addWidget(self.ok_button)
        root.addLayout(action_row)

    def _apply_enter(self, value) -> None:
        progress = max(0.0, min(1.0, float(value)))
        self.setWindowOpacity(progress)
        self.move(
            self._final_pos.x(),
            self._final_pos.y() + int(round(self._motion_offset * (1.0 - progress))),
        )

    def _finish_enter(self) -> None:
        if self._closing:
            return
        self.setWindowOpacity(1.0)
        self.move(self._final_pos)

    def _apply_exit(self, value) -> None:
        progress = max(0.0, min(1.0, float(value)))
        self.setWindowOpacity(progress)
        self.move(
            self._exit_start_pos.x(),
            self._exit_start_pos.y()
            + int(round(self._motion_offset * (1.0 - progress))),
        )

    def _finish_exit(self) -> None:
        if not self._closing:
            return
        self._closing = False
        self._closing_done = True
        QDialog.done(self, self._result)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self._enter_anim.stop()
        self._exit_anim.stop()
        self._closing = False
        self._closing_done = False
        self._final_pos = self.pos()
        if motion.animations_enabled():
            duration = motion.DIALOG_ENTER_DURATION
            curve = motion.EASE_STANDARD_DECELERATE
            self._motion_offset = 8.0
        else:
            duration = motion.REDUCED_FADE_DURATION
            curve = motion.EASE_STANDARD
            self._motion_offset = 0.0
        motion.configure_animation(
            self._enter_anim, duration, curve, reduced_fade=True
        )
        self._enter_anim.setStartValue(0.0)
        self._enter_anim.setEndValue(1.0)
        self._apply_enter(0.0)
        self._enter_anim.start()

    def _request_done(self, result: int) -> None:
        if self._closing or self._closing_done:
            return
        self._result = result
        self._closing = True
        self._enter_anim.stop()
        self._exit_start_pos = self.pos()
        if motion.animations_enabled():
            duration = motion.DIALOG_EXIT_DURATION
            curve = motion.EASE_STANDARD_ACCELERATE
            self._motion_offset = 4.0
        else:
            duration = motion.REDUCED_FADE_DURATION
            curve = motion.EASE_STANDARD
            self._motion_offset = 0.0
        motion.configure_animation(
            self._exit_anim, duration, curve, reduced_fade=True
        )
        self._exit_anim.setStartValue(1.0)
        self._exit_anim.setEndValue(0.0)
        self._exit_anim.start()

    def accept(self) -> None:
        self._request_done(int(QDialog.DialogCode.Accepted))

    def reject(self) -> None:
        self._request_done(int(QDialog.DialogCode.Rejected))

    def closeEvent(self, event) -> None:  # noqa: N802
        if self._closing_done:
            event.accept()
            return
        event.ignore()
        self.reject()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        if event.key() == Qt.Key.Key_Escape:
            self.reject()
            event.accept()
            return
        super().keyPressEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        panel = QRectF(self.rect()).adjusted(
            SHADOW_MARGIN,
            SHADOW_MARGIN,
            -SHADOW_MARGIN,
            -SHADOW_MARGIN,
        )
        paint_elevation(painter, panel, PANEL_RADIUS, self._theme, level=3)
        paint_surface(
            painter,
            panel,
            self._theme.surface_container_high,
            PANEL_RADIUS,
        )
        painter.end()
