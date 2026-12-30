# SPDX-License-Identifier: AGPL-3.0-or-later
"""Material 3 icon and text buttons."""

from __future__ import annotations

from PySide6.QtCore import (
    Property,
    QPropertyAnimation,
    QRectF,
    Qt,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFontMetricsF,
    QKeyEvent,
    QMouseEvent,
    QPainter,
)
from PySide6.QtWidgets import QWidget

from ..theme import (
    Theme,
    blend,
    draw_bird_logo,
    draw_icon,
    m3_font,
    paint_focus_ring,
)
from . import motion


class LogoWidget(QWidget):
    def __init__(self, size: int = 26, parent=None) -> None:
        super().__init__(parent)
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        draw_bird_logo(painter, QRectF(0, 0, self.width(), self.height()))
        painter.end()


class TitleIcon(QWidget):
    """Outlined Material icon shown at the leading edge of a dialog title."""

    def __init__(self, icon_name: str, theme: Theme, size: int = 24, parent=None) -> None:
        super().__init__(parent)
        self._icon_name = icon_name
        self._theme = theme
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        draw_icon(
            painter,
            self._icon_name,
            QRectF(0.0, 0.0, self.width(), self.height()),
            self._theme.secondary,
            2.0,
        )
        painter.end()


class IconButton(QWidget):
    """Material 3 icon button: small 40dp visual, 48dp target, 24dp icon."""

    clicked = Signal()

    def __init__(
        self,
        icon_name: str,
        theme: Theme,
        *,
        visual_size: int = 40,
        target_size: int = 48,
        icon_size: int = 24,
        tray_style: bool = False,
        tooltip: str = "",
        focusable: bool = True,
        surface_attr: str = "surface_container_high",
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._icon_name = icon_name
        self._theme = theme
        self._icon_size = icon_size
        self._visual_size = visual_size
        self._target_size = max(target_size, visual_size)
        self._tonal = tray_style
        self._focusable = focusable
        self._surface_attr = surface_attr
        self._hover = 0.0
        self._pressed = False
        self._hover_anim = QPropertyAnimation(self, b"hoverProgress", self)
        motion.configure_animation(
            self._hover_anim,
            motion.HOVER_DURATION,
            motion.EASE_STANDARD_DECELERATE,
            reduced_fade=True,
        )
        self.setFixedSize(self._target_size, self._target_size)
        self.setFocusPolicy(
            Qt.FocusPolicy.StrongFocus if focusable else Qt.FocusPolicy.NoFocus
        )
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        if tooltip:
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

    def visual_rect(self) -> QRectF:
        side = float(self._visual_size)
        return QRectF(
            (self.width() - side) / 2.0,
            (self.height() - side) / 2.0,
            side,
            side,
        )

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.update()

    def set_icon(self, icon_name: str, tooltip: str | None = None) -> None:
        self._icon_name = icon_name
        if tooltip is not None:
            self.setToolTip(tooltip)
            self.setAccessibleName(tooltip)
        self.update()

    def set_tonal(self, tonal: bool) -> None:
        """Switch between standard and filled tonal icon button states."""

        if self._tonal != tonal:
            self._tonal = tonal
            self.update()

    def enterEvent(self, event) -> None:  # noqa: N802
        self._animate_hover(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._animate_hover(0.0)
        super().leaveEvent(event)

    def focusInEvent(self, event) -> None:  # noqa: N802
        super().focusInEvent(event)
        self.update()

    def focusOutEvent(self, event) -> None:  # noqa: N802
        super().focusOutEvent(event)
        self.update()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        if self._focusable and event.key() in (
            Qt.Key.Key_Space,
            Qt.Key.Key_Return,
            Qt.Key.Key_Enter,
        ):
            self._pressed = True
            self.update()
            self._pressed = False
            self.clicked.emit()
            event.accept()
            return
        super().keyPressEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            if self._focusable:
                self.setFocus(Qt.FocusReason.MouseFocusReason)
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
        theme = self._theme
        rect = self.visual_rect()
        radius = rect.height() / 2.0

        if self._tonal:
            bg = QColor(theme.secondary_container)
            icon_color = QColor(theme.on_secondary_container)
            overlay_base = theme.on_secondary_container
        else:
            bg = QColor(theme.surface_container_high)
            bg.setAlpha(0)
            icon_color = QColor(theme.on_surface_variant)
            overlay_base = theme.on_surface

        if bg.alpha() > 0:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(bg)
            painter.drawRoundedRect(rect, radius, radius)

        focused = self._focusable and self.hasFocus()
        layer_weight = 0.0
        if self._pressed:
            layer_weight = 0.10
        elif focused:
            layer_weight = 0.10
        elif self._hover > 0.001:
            layer_weight = 0.08 * self._hover
        if layer_weight > 0.0:
            base = bg if self._tonal else QColor(getattr(theme, self._surface_attr))
            overlay = blend(base, overlay_base, layer_weight)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(overlay)
            painter.drawRoundedRect(rect, radius, radius)

        if focused:
            ring = rect.adjusted(-2.0, -2.0, 2.0, 2.0)
            paint_focus_ring(painter, ring, ring.height() / 2.0, theme)

        offset = self._icon_size / 2.0
        cx = self.width() / 2.0
        cy = self.height() / 2.0
        icon_rect = QRectF(cx - offset, cy - offset, self._icon_size, self._icon_size)
        draw_icon(painter, self._icon_name, icon_rect, icon_color, 2.0)
        painter.end()


class _M3Button(QWidget):
    """Shared 40dp M3 button container inside a 48dp target."""

    clicked = Signal()
    VISUAL_HEIGHT = 40.0
    TARGET_HEIGHT = 48.0

    def __init__(
        self,
        icon_name: str,
        label: str,
        theme: Theme,
        padding: int,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._icon_name = icon_name
        self._label = label
        self._theme = theme
        self._padding = padding
        self._hover = 0.0
        self._pressed = False
        self._hover_anim = QPropertyAnimation(self, b"hoverProgress", self)
        motion.configure_animation(
            self._hover_anim,
            motion.HOVER_DURATION,
            motion.EASE_STANDARD_DECELERATE,
            reduced_fade=True,
        )
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setFixedHeight(int(self.TARGET_HEIGHT))
        self._resize_to_text()
        self.setAccessibleName(label)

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

    def _resize_to_text(self) -> None:
        metrics = QFontMetricsF(m3_font("label_large"))
        self.setFixedWidth(int(metrics.horizontalAdvance(self._label)) + self._padding)

    def set_label(self, label: str) -> None:
        self._label = label
        self.setAccessibleName(label)
        self._resize_to_text()
        self.update()

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.update()

    def visual_rect(self) -> QRectF:
        return QRectF(2.0, 4.0, self.width() - 4.0, self.VISUAL_HEIGHT)

    def enterEvent(self, event) -> None:  # noqa: N802
        self._animate_hover(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._animate_hover(0.0)
        super().leaveEvent(event)

    def focusInEvent(self, event) -> None:  # noqa: N802
        super().focusInEvent(event)
        self.update()

    def focusOutEvent(self, event) -> None:  # noqa: N802
        super().focusOutEvent(event)
        self.update()

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.clicked.emit()
            event.accept()
            return
        super().keyPressEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.setFocus(Qt.FocusReason.MouseFocusReason)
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

    def _state_weight(self) -> float:
        if self._pressed or self.hasFocus():
            return 0.10
        if self._hover > 0.001:
            return 0.08 * self._hover
        return 0.0


class ActionButton(_M3Button):
    """Material 3 text button with leading 20px icon."""

    def __init__(self, icon_name: str, label: str, theme: Theme, parent=None) -> None:
        super().__init__(icon_name, label, theme, padding=56, parent=parent)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        theme = self._theme
        rect = self.visual_rect()
        radius = rect.height() / 2.0
        weight = self._state_weight()
        if weight > 0:
            layer = blend(theme.surface_container_high, theme.primary, weight)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(layer)
            painter.drawRoundedRect(rect, radius, radius)

        draw_icon(
            painter,
            self._icon_name,
            QRectF(rect.left() + 12.0, rect.center().y() - 10.0, 20.0, 20.0),
            theme.primary,
            2.0,
        )
        painter.setFont(m3_font("label_large"))
        painter.setPen(theme.primary)
        painter.drawText(
            QRectF(rect.left() + 40.0, rect.top(), rect.width() - 50.0, rect.height()),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            self._label,
        )
        if self.hasFocus():
            ring = rect.adjusted(3.0, 3.0, -3.0, -3.0)
            paint_focus_ring(painter, ring, ring.height() / 2.0, theme)
        painter.end()


class FilledButton(_M3Button):
    """Material 3 filled button (kept class name for compatibility)."""

    def __init__(self, label: str, theme: Theme, parent=None) -> None:
        super().__init__("swap", label, theme, padding=72, parent=parent)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        theme = self._theme
        rect = self.visual_rect()
        radius = rect.height() / 2.0
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(theme.primary)
        painter.drawRoundedRect(rect, radius, radius)
        weight = self._state_weight()
        if weight > 0:
            layer = blend(theme.primary, theme.on_primary, weight)
            painter.setBrush(layer)
            painter.drawRoundedRect(rect, radius, radius)

        draw_icon(
            painter,
            self._icon_name,
            QRectF(rect.left() + 16.0, rect.center().y() - 10.0, 20.0, 20.0),
            theme.on_primary,
            2.0,
        )
        painter.setFont(m3_font("label_large"))
        painter.setPen(theme.on_primary)
        painter.drawText(
            QRectF(rect.left() + 44.0, rect.top(), rect.width() - 58.0, rect.height()),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            self._label,
        )
        if self.hasFocus():
            ring = rect.adjusted(3.0, 3.0, -3.0, -3.0)
            paint_focus_ring(painter, ring, ring.height() / 2.0, theme)
        painter.end()


# ---------------------------------------------------------------------------
# Converter window
# ---------------------------------------------------------------------------


class TextButton(_M3Button):
    """Text-only Material 3 dialog action button."""

    def __init__(self, label: str, theme: Theme, parent=None) -> None:
        super().__init__("", label, theme, padding=48, parent=parent)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        theme = self._theme
        rect = self.visual_rect()
        radius = rect.height() / 2.0
        weight = self._state_weight()
        if weight > 0:
            layer = blend(theme.surface_container_high, theme.primary, weight)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(layer)
            painter.drawRoundedRect(rect, radius, radius)
        painter.setFont(m3_font("label_large"))
        painter.setPen(theme.primary)
        painter.drawText(
            rect,
            Qt.AlignmentFlag.AlignCenter,
            self._label,
        )
        if self.hasFocus():
            ring = rect.adjusted(3.0, 3.0, -3.0, -3.0)
            paint_focus_ring(painter, ring, ring.height() / 2.0, theme)
        painter.end()
