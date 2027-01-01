# SPDX-License-Identifier: AGPL-3.0-or-later
"""Material 3 switches, mode badges and connected button groups."""

from __future__ import annotations

from PySide6.QtCore import (
    Property,
    QPointF,
    QPropertyAnimation,
    QRectF,
    QSize,
    Qt,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFontMetricsF,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
)
from PySide6.QtWidgets import QAbstractButton, QSizePolicy, QWidget

from ..theme import (
    SHAPE_SMALL,
    Theme,
    blend,
    draw_icon,
    m3_font,
    paint_focus_ring,
)
from . import motion


class M3Switch(QAbstractButton):
    """Material 3 switch with 52x32 track, 48px target and optional icons.

    Measurements follow the M3 Switch specs:
    - Track: 52x32, full-round, 2px outline when unselected
    - Handle: 16px unselected, 24px selected, 28px pressed
    - Icon: 16px check on the selected handle
    - State layer: 40px circle, target: 48px minimum
    """

    TRACK_W = 52.0
    TRACK_H = 32.0
    TRACK_OUTLINE_W = 2.0
    HANDLE_OFF = 16.0
    HANDLE_ON = 24.0
    HANDLE_PRESSED = 28.0
    ICON_SIZE = 16.0
    STATE_LAYER = 40.0
    TARGET_W = 64.0
    TARGET_H = 48.0
    OFF_CENTER_X = TRACK_H / 2.0
    ON_CENTER_X = TRACK_W - TRACK_H / 2.0

    def __init__(
        self,
        theme: Theme,
        checked: bool = False,
        parent=None,
        *,
        surface_attr: str = "surface_container_high",
    ) -> None:
        super().__init__(parent)
        self._theme = theme
        self._surface_attr = surface_attr
        self._hover = False
        self._keyboard_focus = False
        self._progress = 1.0 if checked else 0.0
        self.setCheckable(True)
        self.setChecked(checked)
        self.setFixedSize(int(self.TARGET_W), int(self.TARGET_H))
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self._anim = QPropertyAnimation(self, b"switchProgress", self)
        motion.configure_animation(
            self._anim,
            motion.SELECTION_DURATION,
            motion.EASE_STANDARD,
        )
        self.pressed.connect(self.update)
        self.released.connect(self.update)
        self.toggled.connect(self._animate_toggle)

    def _get_progress(self) -> float:
        return self._progress

    def _set_progress(self, value: float) -> None:
        self._progress = max(0.0, min(1.0, float(value)))
        self.update()

    switchProgress = Property(float, _get_progress, _set_progress)

    def _animate_toggle(self, checked: bool) -> None:
        self._anim.stop()
        target = 1.0 if checked else 0.0
        if not motion.animations_enabled():
            self._set_progress(target)
            return
        motion.configure_animation(
            self._anim,
            motion.SELECTION_DURATION,
            motion.EASE_STANDARD,
        )
        self._anim.setStartValue(self._progress)
        self._anim.setEndValue(target)
        self._anim.start()

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.update()

    def focusInEvent(self, event) -> None:  # noqa: N802
        self._keyboard_focus = event.reason() in (
            Qt.FocusReason.TabFocusReason,
            Qt.FocusReason.BacktabFocusReason,
            Qt.FocusReason.ShortcutFocusReason,
        )
        super().focusInEvent(event)
        self.update()

    def focusOutEvent(self, event) -> None:  # noqa: N802
        self._keyboard_focus = False
        super().focusOutEvent(event)
        self.update()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.click()
            event.accept()
            return
        super().keyPressEvent(event)

    def track_rect(self) -> QRectF:
        """Return the 52x32 track rect in widget coordinates."""

        x = (self.width() - self.TRACK_W) / 2.0
        y = (self.height() - self.TRACK_H) / 2.0
        return QRectF(x, y, self.TRACK_W, self.TRACK_H)

    def handle_center(self) -> QPointF:
        track = self.track_rect()
        offset_x = self.ON_CENTER_X if self.isChecked() else self.OFF_CENTER_X
        return QPointF(track.left() + offset_x, track.center().y())

    def handle_size(self) -> float:
        if self.isDown():
            return self.HANDLE_PRESSED
        return self.HANDLE_ON if self.isChecked() else self.HANDLE_OFF

    def _progress_center(self) -> QPointF:
        track = self.track_rect()
        x = self.OFF_CENTER_X + (self.ON_CENTER_X - self.OFF_CENTER_X) * self._progress
        return QPointF(track.left() + x, track.center().y())

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        theme = self._theme
        track = self.track_rect()
        t = self._progress
        pressed = self.isDown()
        focused = self._keyboard_focus
        interactive = self._hover or pressed or focused
        center = self._progress_center()

        # 40px circular state layer centered on the animated handle.
        if interactive:
            layer_color = blend(theme.on_surface, theme.primary, t)
            surface = QColor(getattr(theme, self._surface_attr))
            if pressed or focused:
                weight = 0.10
            else:
                weight = 0.08
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(blend(surface, layer_color, weight))
            radius = self.STATE_LAYER / 2.0
            painter.drawEllipse(center, radius, radius)

        track_color = blend(theme.surface_container_highest, theme.primary, t)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(track_color)
        radius = track.height() / 2.0
        painter.drawRoundedRect(track, radius, radius)

        if t < 0.999:
            inset = self.TRACK_OUTLINE_W / 2.0
            outline_rect = track.adjusted(inset, inset, -inset, -inset)
            outline_radius = outline_rect.height() / 2.0
            outline_color = blend(theme.outline, track_color, t)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(outline_color, self.TRACK_OUTLINE_W))
            painter.drawRoundedRect(outline_rect, outline_radius, outline_radius)

        off_handle = theme.on_surface_variant if interactive else theme.outline
        on_handle = theme.primary_container if interactive else theme.on_primary
        handle_color = blend(off_handle, on_handle, t)
        diameter = self.HANDLE_PRESSED if pressed else self.HANDLE_OFF + (
            self.HANDLE_ON - self.HANDLE_OFF
        ) * t
        handle_radius = diameter / 2.0
        handle_rect = QRectF(
            center.x() - handle_radius,
            center.y() - handle_radius,
            diameter,
            diameter,
        )
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(handle_color)
        painter.drawEllipse(handle_rect)

        icon_alpha = max(0.0, min(1.0, (t - 0.35) / 0.65))
        if icon_alpha > 0.0:
            icon_color = theme.primary if interactive else theme.on_primary_container
            icon_rect = QRectF(
                center.x() - self.ICON_SIZE / 2.0,
                center.y() - self.ICON_SIZE / 2.0,
                self.ICON_SIZE,
                self.ICON_SIZE,
            )
            painter.setOpacity(icon_alpha)
            draw_icon(painter, "check", icon_rect, icon_color, 2.4)
            painter.setOpacity(1.0)

        # Focus indicator: 3px secondary ring, offset 2px outside the track.
        if focused:
            ring = track.adjusted(-3.5, -3.5, 3.5, 3.5)
            paint_focus_ring(painter, ring, ring.height() / 2.0, theme)
        painter.end()


class M3CheckBox(QAbstractButton):
    """Material 3 checkbox with animated check mark and state layers.

    Measurements follow the M3 Checkbox specs:
    - Container: 18x18, 2dp rounded corners, 2dp outline when unselected
    - Icon: 18dp check mark, on-primary when selected
    - State layer: 40dp circle, 48dp minimum target height
    - Label: body large, 48dp start offset
    """

    BOX = 18.0
    BOX_RADIUS = 2.0
    STATE_LAYER = 40.0
    TARGET_H = 48.0
    LABEL_OFFSET = 48.0

    def __init__(
        self,
        text: str,
        theme: Theme,
        checked: bool = False,
        parent=None,
        *,
        surface_attr: str = "surface_container_high",
    ) -> None:
        super().__init__(parent)
        self._theme = theme
        self._surface_attr = surface_attr
        self._check = 1.0 if checked else 0.0
        self._hover = 0.0
        self._keyboard_focus = False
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
        self.setFixedHeight(int(self.TARGET_H))
        self.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setAccessibleName(text)
        self.pressed.connect(self.update)
        self.released.connect(self.update)
        self.toggled.connect(self._animate_check)

    def setText(self, text: str) -> None:  # noqa: N802
        super().setText(text)
        if hasattr(self, "_theme"):
            self.setAccessibleName(text)
            self.updateGeometry()
            self.update()

    def sizeHint(self) -> QSize:  # noqa: N802
        metrics = QFontMetricsF(m3_font("body_large"))
        width = int(metrics.horizontalAdvance(self.text()) + self.LABEL_OFFSET + 16)
        return QSize(max(120, width), int(self.TARGET_H))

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

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.update()

    def focusInEvent(self, event) -> None:  # noqa: N802
        self._keyboard_focus = event.reason() in (
            Qt.FocusReason.TabFocusReason,
            Qt.FocusReason.BacktabFocusReason,
            Qt.FocusReason.ShortcutFocusReason,
        )
        super().focusInEvent(event)
        self.update()

    def focusOutEvent(self, event) -> None:  # noqa: N802
        self._keyboard_focus = False
        super().focusOutEvent(event)
        self.update()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        if event.key() in (
            Qt.Key.Key_Space,
            Qt.Key.Key_Return,
            Qt.Key.Key_Enter,
        ):
            self.click()
            event.accept()
            return
        super().keyPressEvent(event)

    def enterEvent(self, event) -> None:  # noqa: N802
        self._animate_hover(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._animate_hover(0.0)
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        theme = self._theme
        enabled = self.isEnabled()
        center = QPointF(self.STATE_LAYER / 2.0, self.height() / 2.0)
        radius = self.STATE_LAYER / 2.0
        surface = QColor(getattr(theme, self._surface_attr))
        weight = 0.0
        if enabled:
            if self.isDown() or self._keyboard_focus:
                weight = 0.10
            elif self._hover > 0.001:
                weight = 0.08 * self._hover
        if weight > 0.0:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(blend(surface, theme.on_surface, weight))
            painter.drawEllipse(center, radius, radius)

        box = QRectF(
            center.x() - self.BOX / 2.0,
            center.y() - self.BOX / 2.0,
            self.BOX,
            self.BOX,
        )
        t = self._check
        if not enabled:
            fill = blend(surface, theme.on_surface, 0.12)
            outline = blend(surface, theme.on_surface, 0.38)
            check_color = surface
        else:
            fill = blend(surface, theme.primary, t)
            outline = blend(theme.on_surface_variant, theme.primary, t)
            check_color = theme.on_primary

        painter.setBrush(fill)
        outline_width = 2.0 * (1.0 - t)
        if outline_width > 0.05:
            painter.setPen(QPen(outline, outline_width))
        else:
            painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(box, self.BOX_RADIUS, self.BOX_RADIUS)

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

        if self._keyboard_focus and enabled:
            ring = box.adjusted(-3.5, -3.5, 3.5, 3.5)
            paint_focus_ring(painter, ring, self.BOX_RADIUS + 3.5, theme)

        painter.setFont(m3_font("body_large"))
        if enabled:
            text_color = theme.on_surface
        else:
            text_color = blend(surface, theme.on_surface, 0.38)
        painter.setPen(text_color)
        painter.drawText(
            QRectF(
                self.LABEL_OFFSET,
                0.0,
                max(0.0, self.width() - self.LABEL_OFFSET),
                self.height(),
            ),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            self.text(),
        )
        painter.end()


class ModeBadge(QWidget):
    """Material 3 tonal chip showing the active typing mode."""

    clicked = Signal()
    CHIP_H = 32.0
    WIDTH = 128

    def __init__(self, theme: Theme, mode: str = "english", parent=None) -> None:
        super().__init__(parent)
        self._theme = theme
        self._mode = mode
        self._hover = 0.0
        self._pressed = False
        self._mode_mix = 1.0
        self._from_container, self._from_on = theme.mode_colors(mode)
        self._to_container = QColor(self._from_container)
        self._to_on = QColor(self._from_on)
        self._hover_anim = QPropertyAnimation(self, b"hoverProgress", self)
        motion.configure_animation(
            self._hover_anim,
            motion.HOVER_DURATION,
            motion.EASE_STANDARD_DECELERATE,
            reduced_fade=True,
        )
        self._mode_anim = QVariantAnimation(self)
        motion.configure_animation(
            self._mode_anim,
            motion.SELECTION_DURATION,
            motion.EASE_STANDARD,
        )
        self._mode_anim.setStartValue(0.0)
        self._mode_anim.setEndValue(1.0)
        self._mode_anim.valueChanged.connect(self._on_mode_progress)
        self._mode_anim.finished.connect(self._on_mode_finished)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(self.WIDTH, 44)
        self.setAccessibleName(self._label())

    def _label(self) -> str:
        return {
            "classic": "বা • Classic",
            "unicode": "ইউ • Unicode",
            "english": "English",
        }.get(self._mode, self._mode)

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

    def _display_colors(self) -> tuple[QColor, QColor]:
        return (
            blend(self._from_container, self._to_container, self._mode_mix),
            blend(self._from_on, self._to_on, self._mode_mix),
        )

    def _on_mode_progress(self, value) -> None:
        self._mode_mix = max(0.0, min(1.0, float(value)))
        self.update()

    def _on_mode_finished(self) -> None:
        self._mode_mix = 1.0
        self.update()

    def mode(self) -> str:
        return self._mode

    def set_mode(self, mode: str) -> None:
        if mode == self._mode:
            return
        current_container, current_on = self._display_colors()
        self._mode_anim.stop()
        self._mode = mode
        self.setAccessibleName(self._label())
        target_container, target_on = self._theme.mode_colors(mode)
        self._from_container = current_container
        self._from_on = current_on
        self._to_container = QColor(target_container)
        self._to_on = QColor(target_on)
        if not motion.animations_enabled():
            self._mode_mix = 1.0
            self.update()
            return
        motion.configure_animation(
            self._mode_anim,
            motion.SELECTION_DURATION,
            motion.EASE_STANDARD,
        )
        self._mode_mix = 0.0
        self._mode_anim.start()
        self.update()

    def set_theme(self, theme: Theme) -> None:
        self._mode_anim.stop()
        self._theme = theme
        container, on_container = theme.mode_colors(self._mode)
        self._from_container = QColor(container)
        self._from_on = QColor(on_container)
        self._to_container = QColor(container)
        self._to_on = QColor(on_container)
        self._mode_mix = 1.0
        self.update()

    def enterEvent(self, event) -> None:  # noqa: N802
        self._animate_hover(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._animate_hover(0.0)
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
        container, on_container = self._display_colors()
        rect = QRectF(
            0.5,
            (self.height() - self.CHIP_H) / 2.0 + 0.5,
            self.width() - 1.0,
            self.CHIP_H - 1.0,
        )
        radius = SHAPE_SMALL

        painter.save()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(container)
        painter.drawRoundedRect(rect, radius, radius)

        if self._hover > 0.001 or self._pressed:
            overlay = blend(
                container,
                on_container,
                0.10 if self._pressed else 0.08 * self._hover,
            )
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(overlay)
            painter.drawRoundedRect(rect, radius, radius)

        bengali = self._mode != "english"
        font = m3_font("label_large", bengali)
        painter.setFont(font)
        painter.setPen(on_container)
        text_rect = QRectF(rect.left() + 12.0, rect.top(), rect.width() - 44.0, rect.height())
        painter.drawText(
            text_rect,
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            self._label(),
        )

        draw_icon(
            painter,
            "chevron_down",
            QRectF(rect.right() - 28.0, rect.center().y() - 9.0, 18.0, 18.0),
            on_container,
            2.0,
        )
        painter.restore()
        painter.end()


def _segment_path(
    rect: QRectF,
    top_left: float,
    top_right: float,
    bottom_right: float,
    bottom_left: float,
) -> QPainterPath:
    max_radius = min(rect.width(), rect.height()) / 2.0
    tl = min(top_left, max_radius)
    tr = min(top_right, max_radius)
    br = min(bottom_right, max_radius)
    bl = min(bottom_left, max_radius)
    path = QPainterPath()
    path.moveTo(rect.left() + tl, rect.top())
    path.lineTo(rect.right() - tr, rect.top())
    path.quadTo(rect.right(), rect.top(), rect.right(), rect.top() + tr)
    path.lineTo(rect.right(), rect.bottom() - br)
    path.quadTo(rect.right(), rect.bottom(), rect.right() - br, rect.bottom())
    path.lineTo(rect.left() + bl, rect.bottom())
    path.quadTo(rect.left(), rect.bottom(), rect.left(), rect.bottom() - bl)
    path.lineTo(rect.left(), rect.top() + tl)
    path.quadTo(rect.left(), rect.top(), rect.left() + tl, rect.top())
    path.closeSubpath()
    return path


class SegmentedControl(QWidget):
    """M3 Expressive connected button group used for exclusive options."""

    changed = Signal(str)
    VISUAL_HEIGHT = 40.0
    TARGET_HEIGHT = 48.0
    GAP = 2.0

    def __init__(
        self,
        options: list[tuple[str, str]],
        theme: Theme,
        current: str,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._options = options
        self._theme = theme
        self._current = current
        self._visual_rects: list[QRectF] = []
        self._hit_rects: list[QRectF] = []
        self._hover_index = -1
        self._pressed_index = -1
        self._focus_index = 0
        current_index = next(
            (i for i, (key, _label) in enumerate(options) if key == current), 0
        )
        self._indicator_pos = float(current_index)
        self._indicator_anim = QPropertyAnimation(self, b"indicatorPos", self)
        motion.configure_animation(
            self._indicator_anim,
            motion.SELECTION_DURATION,
            motion.EASE_STANDARD,
        )
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setMouseTracking(True)
        self.setFixedHeight(int(self.TARGET_HEIGHT))
        self.setMinimumWidth(190)
        self.setAccessibleName(", ".join(label for _, label in options))
        self.setAccessibleDescription("Single-select connected button group")

    def _get_indicator_pos(self) -> float:
        return self._indicator_pos

    def _set_indicator_pos(self, value: float) -> None:
        self._indicator_pos = float(value)
        self.update()

    indicatorPos = Property(float, _get_indicator_pos, _set_indicator_pos)

    def _option_index(self, key: str) -> int:
        for index, (option_key, _label) in enumerate(self._options):
            if option_key == key:
                return index
        return -1

    def _select_key(self, key: str, *, animate: bool) -> bool:
        if key == self._current:
            return False
        index = self._option_index(key)
        if index < 0:
            return False
        self._current = key
        self._indicator_anim.stop()
        if animate and self.isVisible() and motion.animations_enabled():
            motion.configure_animation(
                self._indicator_anim,
                motion.SELECTION_DURATION,
                motion.EASE_STANDARD,
            )
            self._indicator_anim.setStartValue(self._indicator_pos)
            self._indicator_anim.setEndValue(float(index))
            self._indicator_anim.start()
        else:
            self._indicator_pos = float(index)
        self.update()
        return True

    def _layout_segments(self) -> None:
        count = max(1, len(self._options))
        visual_h = self.VISUAL_HEIGHT
        y = (self.height() - visual_h) / 2.0
        total_gap = self.GAP * (count - 1)
        seg_w = max(1.0, (self.width() - total_gap) / count)
        self._visual_rects = []
        self._hit_rects = []
        x = 0.0
        for _ in self._options:
            self._visual_rects.append(QRectF(x + 0.5, y + 0.5, seg_w - 1.0, visual_h - 1.0))
            self._hit_rects.append(QRectF(x, 0.0, seg_w, float(self.height())))
            x += seg_w + self.GAP

    def _index_at(self, pos: QPointF) -> int:
        for index, rect in enumerate(self._hit_rects):
            if rect.contains(pos):
                return index
        return -1

    def current(self) -> str:
        return self._current

    def set_current(self, key: str) -> None:
        index = self._option_index(key)
        if index >= 0 and key != self._current:
            self._current = key
            self._indicator_anim.stop()
            self._indicator_pos = float(index)
            self.update()

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.update()

    def enterEvent(self, event) -> None:  # noqa: N802
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover_index = -1
        self._pressed_index = -1
        self.update()
        super().leaveEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        index = self._index_at(event.position())
        if index != self._hover_index:
            self._hover_index = index
            self.update()
        super().mouseMoveEvent(event)

    def focusInEvent(self, event) -> None:  # noqa: N802
        super().focusInEvent(event)
        self._focus_index = max(0, min(self._focus_index, len(self._options) - 1))
        self.update()

    def focusOutEvent(self, event) -> None:  # noqa: N802
        super().focusOutEvent(event)
        self.update()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        count = len(self._options)
        if count and event.key() in (Qt.Key.Key_Left, Qt.Key.Key_Up):
            self._focus_index = (self._focus_index - 1) % count
            self.update()
            event.accept()
            return
        if count and event.key() in (Qt.Key.Key_Right, Qt.Key.Key_Down):
            self._focus_index = (self._focus_index + 1) % count
            self.update()
            event.accept()
            return
        if count and event.key() == Qt.Key.Key_Home:
            self._focus_index = 0
            self.update()
            event.accept()
            return
        if count and event.key() == Qt.Key.Key_End:
            self._focus_index = count - 1
            self.update()
            event.accept()
            return
        if count and event.key() in (
            Qt.Key.Key_Space,
            Qt.Key.Key_Return,
            Qt.Key.Key_Enter,
        ):
            key = self._options[self._focus_index][0]
            if self._select_key(key, animate=True):
                self.changed.emit(key)
            event.accept()
            return
        super().keyPressEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.setFocus(Qt.FocusReason.MouseFocusReason)
            index = self._index_at(event.position())
            self._pressed_index = index
            if index >= 0:
                self._focus_index = index
            self.update()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self._pressed_index >= 0:
            index = self._pressed_index
            self._pressed_index = -1
            if self._index_at(event.position()) == index:
                key = self._options[index][0]
                if self._select_key(key, animate=True):
                    self.changed.emit(key)
            self.update()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        theme = self._theme
        self._layout_segments()
        count = len(self._options)
        outer = self.VISUAL_HEIGHT / 2.0
        focused = self.hasFocus()

        radii_list: list[tuple[float, float, float, float]] = []
        for index, rect in enumerate(self._visual_rects):
            selected = self._options[index][0] == self._current
            hovered = index == self._hover_index and not selected
            pressed = index == self._pressed_index
            inner = 4.0 if pressed else 8.0
            if count == 1:
                radii = (outer, outer, outer, outer)
            elif index == 0:
                radii = (outer, inner, inner, outer)
            elif index == count - 1:
                radii = (inner, outer, outer, inner)
            else:
                radii = (inner, inner, inner, inner)
            radii_list.append(radii)
            path = _segment_path(rect, *radii)
            if not selected and (
                pressed or hovered or (focused and index == self._focus_index)
            ):
                weight = 0.10 if pressed or (focused and index == self._focus_index) else 0.08
                fill = blend(theme.surface_container_high, theme.on_surface, weight)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(fill)
                painter.drawPath(path)
            if not selected:
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.setPen(QPen(theme.outline, 1.0))
                painter.drawPath(path)

        if count:
            low = max(0, min(count - 1, int(self._indicator_pos)))
            high = max(0, min(count - 1, low + 1))
            frac = max(0.0, min(1.0, self._indicator_pos - low))
            rect_low = self._visual_rects[low]
            rect_high = self._visual_rects[high]
            indicator = QRectF(
                rect_low.left() + (rect_high.left() - rect_low.left()) * frac,
                rect_low.top() + (rect_high.top() - rect_low.top()) * frac,
                rect_low.width() + (rect_high.width() - rect_low.width()) * frac,
                rect_low.height() + (rect_high.height() - rect_low.height()) * frac,
            )
            current_index = self._option_index(self._current)
            fill = QColor(theme.secondary_container)
            if self._pressed_index == current_index:
                fill = blend(fill, theme.on_secondary_container, 0.10)
            elif self._hover_index == current_index or (
                focused and current_index == self._focus_index
            ):
                fill = blend(fill, theme.on_secondary_container, 0.08)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(fill)
            painter.drawPath(
                _segment_path(
                    indicator, outer, outer, outer, outer
                )
            )

        for index, ((key, label), rect) in enumerate(zip(self._options, self._visual_rects)):
            selected = key == self._current
            radii = radii_list[index]
            if focused and index == self._focus_index:
                inset = 2.5
                ring_rect = rect.adjusted(inset, inset, -inset, -inset)
                ring_radii = tuple(max(0.0, r - inset) for r in radii)
                ring_path = _segment_path(ring_rect, *ring_radii)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.setPen(QPen(theme.secondary, 3.0))
                painter.drawPath(ring_path)

            font = m3_font("label_large")
            painter.setFont(font)
            painter.setPen(theme.on_secondary_container if selected else theme.on_surface)
            metrics = QFontMetricsF(font)
            text_w = metrics.horizontalAdvance(label)
            icon_w = 18.0 if selected else 0.0
            gap = 8.0 if selected else 0.0
            total_w = text_w + icon_w + gap
            start_x = rect.center().x() - total_w / 2.0
            if selected:
                draw_icon(
                    painter,
                    "check",
                    QRectF(start_x, rect.center().y() - 9.0, 18.0, 18.0),
                    theme.on_secondary_container,
                    2.2,
                )
                start_x += icon_w + gap
            painter.drawText(
                QRectF(start_x, rect.top(), text_w + 2.0, rect.height()),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                label,
            )
        painter.end()
