# SPDX-License-Identifier: AGPL-3.0-or-later
"""Material 3 dialog shell and draggable title bar."""

from __future__ import annotations

from PySide6.QtCore import QPoint, QPropertyAnimation, QRectF, Qt
from PySide6.QtGui import QMouseEvent, QPainter
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ..theme import (
    SHAPE_EXTRA_LARGE,
    Theme,
    m3_font,
    paint_elevation,
    paint_surface,
)
from . import motion
from .buttons import IconButton, LogoWidget, TitleIcon
from .helpers import set_label_color


SHADOW_MARGIN = 20
DIALOG_RADIUS = SHAPE_EXTRA_LARGE
DIALOG_ENTER_OFFSET = 8
DIALOG_EXIT_OFFSET = 4


class M3TitleBar(QWidget):
    """Draggable Material 3 dialog title bar."""

    def __init__(
        self,
        title: str,
        theme: Theme,
        *,
        show_minimize: bool = True,
        show_close: bool = True,
        icon_name: str | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._theme = theme
        self._press_global: QPoint | None = None
        self._window_start: QPoint | None = None
        self.setFixedHeight(48)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        if icon_name:
            self.logo = TitleIcon(icon_name, theme, 24, self)
        else:
            self.logo = LogoWidget(24, self)
        layout.addWidget(self.logo)
        layout.addSpacing(16)
        self.title_label = QLabel(title, self)
        self.title_label.setFont(m3_font("headline_small"))
        layout.addWidget(self.title_label)
        layout.addStretch(1)

        self.minimize_button: IconButton | None = None
        if show_minimize:
            self.minimize_button = IconButton(
                "minimize",
                theme,
                visual_size=40,
                target_size=48,
                icon_size=24,
                tooltip="Minimize",
                parent=self,
            )
            layout.addWidget(self.minimize_button)
            layout.addSpacing(4)
        self.close_button: IconButton | None = None
        if show_close:
            self.close_button = IconButton(
                "close",
                theme,
                visual_size=40,
                target_size=48,
                icon_size=24,
                tooltip="Close",
                parent=self,
            )
            layout.addWidget(self.close_button)

        self.set_theme(theme)

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        if hasattr(self.logo, "set_theme"):
            self.logo.set_theme(theme)
        set_label_color(self.title_label, theme.on_surface)
        if self.minimize_button:
            self.minimize_button.set_theme(theme)
        if self.close_button:
            self.close_button.set_theme(theme)
        self.update()

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_global = event.globalPosition().toPoint()
            self._window_start = self.window().pos()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if (
            self._press_global is not None
            and self._window_start is not None
            and (event.buttons() & Qt.MouseButton.LeftButton)
        ):
            delta = event.globalPosition().toPoint() - self._press_global
            self.window().move(self._window_start + delta)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self._press_global = None
        self._window_start = None
        super().mouseReleaseEvent(event)


class M3Dialog(QDialog):
    """Frameless Material 3 dialog surface with elevation and draggable title."""

    def __init__(
        self,
        title: str,
        theme: Theme,
        *,
        show_minimize: bool = True,
        icon_name: str | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._theme = theme
        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setModal(False)
        self.setFont(m3_font("body_medium"))
        self._animating_close = False
        self._rest_pos = QPoint(0, 0)
        self._enter_pos_anim = QPropertyAnimation(self, b"pos", self)
        self._enter_opacity_anim = QPropertyAnimation(self, b"windowOpacity", self)
        self._exit_pos_anim = QPropertyAnimation(self, b"pos", self)
        self._exit_opacity_anim = QPropertyAnimation(self, b"windowOpacity", self)
        self._enter_opacity_anim.finished.connect(self._finish_enter)
        self._exit_opacity_anim.finished.connect(self._finish_exit)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(
            SHADOW_MARGIN + 24,
            SHADOW_MARGIN + 24,
            SHADOW_MARGIN + 24,
            SHADOW_MARGIN + 24,
        )
        outer.setSpacing(16)

        self.title_bar = M3TitleBar(
            title,
            theme,
            show_minimize=show_minimize,
            show_close=True,
            icon_name=icon_name,
            parent=self,
        )
        outer.addWidget(self.title_bar)
        if self.title_bar.minimize_button is not None:
            self.title_bar.minimize_button.clicked.connect(self.hide)
        if self.title_bar.close_button is not None:
            self.title_bar.close_button.clicked.connect(self.hide)

        self.body = QVBoxLayout()
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(12)
        outer.addLayout(self.body, 1)

    def _stop_dialog_animations(self) -> None:
        for animation in (
            self._enter_pos_anim,
            self._enter_opacity_anim,
            self._exit_pos_anim,
            self._exit_opacity_anim,
        ):
            animation.stop()

    def _finish_enter(self) -> None:
        if self._animating_close:
            return
        self.setWindowOpacity(1.0)
        self.move(self._rest_pos)

    def _finish_exit(self) -> None:
        if not self._animating_close:
            return
        self._animating_close = False
        super().hide()
        self.setWindowOpacity(1.0)
        self.move(self._rest_pos)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self._stop_dialog_animations()
        self._animating_close = False
        self._rest_pos = self.pos()
        if motion.animations_enabled():
            start_pos = self._rest_pos + QPoint(0, DIALOG_ENTER_OFFSET)
            self.move(start_pos)
            self.setWindowOpacity(0.0)
            motion.configure_animation(
                self._enter_pos_anim,
                motion.DIALOG_ENTER_DURATION,
                motion.EASE_STANDARD_DECELERATE,
            )
            self._enter_pos_anim.setStartValue(start_pos)
            self._enter_pos_anim.setEndValue(self._rest_pos)
            motion.configure_animation(
                self._enter_opacity_anim,
                motion.DIALOG_ENTER_DURATION,
                motion.EASE_STANDARD_DECELERATE,
            )
            self._enter_opacity_anim.setStartValue(0.0)
            self._enter_opacity_anim.setEndValue(1.0)
            self._enter_pos_anim.start()
            self._enter_opacity_anim.start()
            return
        self.setWindowOpacity(0.0)
        motion.configure_animation(
            self._enter_opacity_anim,
            motion.REDUCED_FADE_DURATION,
            motion.EASE_STANDARD,
            reduced_fade=True,
        )
        self._enter_opacity_anim.setStartValue(0.0)
        self._enter_opacity_anim.setEndValue(1.0)
        self._enter_opacity_anim.start()

    def show(self) -> None:
        if self._animating_close:
            self._stop_dialog_animations()
            self._animating_close = False
            self.setWindowOpacity(1.0)
            self.move(self._rest_pos)
        super().show()

    def hide(self) -> None:  # noqa: N802
        if not self.isVisible():
            super().hide()
            return
        if self._animating_close:
            return
        self._animating_close = True
        self._enter_pos_anim.stop()
        self._enter_opacity_anim.stop()
        if motion.animations_enabled():
            end_pos = self._rest_pos + QPoint(0, DIALOG_EXIT_OFFSET)
            motion.configure_animation(
                self._exit_pos_anim,
                motion.DIALOG_EXIT_DURATION,
                motion.EASE_STANDARD_ACCELERATE,
            )
            self._exit_pos_anim.setStartValue(self.pos())
            self._exit_pos_anim.setEndValue(end_pos)
            motion.configure_animation(
                self._exit_opacity_anim,
                motion.DIALOG_EXIT_DURATION,
                motion.EASE_STANDARD_ACCELERATE,
            )
            self._exit_opacity_anim.setStartValue(self.windowOpacity())
            self._exit_opacity_anim.setEndValue(0.0)
            self._exit_pos_anim.start()
            self._exit_opacity_anim.start()
            return
        motion.configure_animation(
            self._exit_opacity_anim,
            motion.REDUCED_FADE_DURATION,
            motion.EASE_STANDARD,
            reduced_fade=True,
        )
        self._exit_opacity_anim.setStartValue(self.windowOpacity())
        self._exit_opacity_anim.setEndValue(0.0)
        self._exit_opacity_anim.start()

    def hide_immediately(self) -> None:
        self._stop_dialog_animations()
        self._animating_close = False
        self.setWindowOpacity(1.0)
        if self._rest_pos is not None:
            self.move(self._rest_pos)
        super().hide()

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.title_bar.set_theme(theme)
        self.update()

    def focus_first(self) -> None:
        """Move focus to the first interactive element inside the dialog body."""

        for child in self.findChildren(QWidget):
            if isinstance(child, M3TitleBar) or self.title_bar.isAncestorOf(child):
                continue
            if not child.isVisibleTo(self) or not child.isEnabled():
                continue
            if child.focusPolicy() & Qt.FocusPolicy.TabFocus:
                child.setFocus(Qt.FocusReason.TabFocusReason)
                return

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() == Qt.Key.Key_Escape:
            self.hide()
            event.accept()
            return
        super().keyPressEvent(event)

    def panel_rect(self) -> QRectF:
        return QRectF(self.rect()).adjusted(
            SHADOW_MARGIN,
            SHADOW_MARGIN,
            -SHADOW_MARGIN,
            -SHADOW_MARGIN,
        )

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        panel = self.panel_rect()
        paint_elevation(painter, panel, DIALOG_RADIUS, self._theme, level=3)
        paint_surface(
            painter,
            panel,
            self._theme.surface_container_high,
            DIALOG_RADIUS,
        )
        painter.end()

    def closeEvent(self, event) -> None:  # noqa: N802
        event.ignore()
        self.hide()
