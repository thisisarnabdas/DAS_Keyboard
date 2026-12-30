# SPDX-License-Identifier: AGPL-3.0-or-later
"""Material 3 modal About dialog."""

from __future__ import annotations

from PySide6.QtCore import QPoint, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QKeyEvent, QMouseEvent, QPainter, QPainterPath
from PySide6.QtWidgets import (
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from ..theme import SHAPE_EXTRA_LARGE, Theme, m3_font, paint_elevation, paint_surface
from . import motion
from .buttons import TextButton
from .helpers import set_label_color


class AboutDialog(QWidget):
    """Material 3 basic modal dialog with scrim, headline, body and one action."""

    PANEL_WIDTH = 420

    def __init__(self, theme: Theme, parent) -> None:
        super().__init__(parent)
        self._theme = theme
        parent_rect = parent.panel_rect().toRect()
        self.setGeometry(parent_rect)
        self.setAccessibleName("About DAS Keyboard")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self._closing = False
        self._progress = 1.0
        self._motion_offset = 0.0
        self._panel_home = QPoint(0, 0)
        self._progress_anim = QVariantAnimation(self)
        self._progress_anim.valueChanged.connect(self._on_progress)
        self._progress_anim.finished.connect(self._on_anim_finished)

        self.panel = QWidget(self)
        self.panel.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        layout = QVBoxLayout(self.panel)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(0)

        self.headline = QLabel("About DAS Keyboard", self.panel)
        self.headline.setFont(m3_font("headline_small"))
        self.copyright_label = QLabel("Copyright Arnab Das 2026", self.panel)
        self.copyright_label.setFont(m3_font("body_medium"))
        self.license_label = QLabel(
            "License: GNU Affero General Public License v3.0 or later", self.panel
        )
        self.license_label.setFont(m3_font("body_medium"))
        layout.addWidget(self.headline)
        layout.addSpacing(16)
        layout.addWidget(self.copyright_label)
        layout.addSpacing(8)
        layout.addWidget(self.license_label)
        layout.addSpacing(24)

        action_row = QHBoxLayout()
        action_row.setContentsMargins(0, 0, 0, 0)
        action_row.addStretch(1)
        self.ok_button = TextButton("OK", theme, self.panel)
        self.ok_button.clicked.connect(self.close_overlay)
        action_row.addWidget(self.ok_button)
        layout.addLayout(action_row)

        self._panel_effect = QGraphicsOpacityEffect(self.panel)
        self._panel_effect.setOpacity(1.0)
        self.panel.setGraphicsEffect(self._panel_effect)

        self.set_theme(theme)
        self._layout_panel()

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        set_label_color(self.headline, theme.on_surface)
        for label in (self.copyright_label, self.license_label):
            set_label_color(label, theme.on_surface_variant)
        self.ok_button.set_theme(theme)
        self.update()

    def _layout_panel(self) -> None:
        self.panel.layout().activate()
        height = self.panel.sizeHint().height()
        self.panel.setFixedSize(self.PANEL_WIDTH, height)
        self._panel_home = QPoint(
            (self.width() - self.PANEL_WIDTH) // 2,
            max(24, (self.height() - height) // 2),
        )
        self._apply_progress(self._progress)

    def _apply_progress(self, value) -> None:
        self._progress = max(0.0, min(1.0, float(value)))
        if not hasattr(self, "_panel_effect"):
            return
        self._panel_effect.setOpacity(self._progress)
        self.panel.move(
            self._panel_home.x(),
            self._panel_home.y()
            + int(round(self._motion_offset * (1.0 - self._progress))),
        )
        self.update()

    def _on_progress(self, value) -> None:
        self._apply_progress(value)

    def _on_anim_finished(self) -> None:
        if self._closing:
            self._closing = False
            self.hide()
            self.deleteLater()
            return
        self._apply_progress(1.0)

    def resizeEvent(self, event) -> None:  # noqa: N802
        self._layout_panel()
        super().resizeEvent(event)

    def showEvent(self, event) -> None:  # noqa: N802
        self._layout_panel()
        self.raise_()
        super().showEvent(event)
        self._closing = False
        self._progress_anim.stop()
        if motion.animations_enabled():
            duration = motion.DIALOG_ENTER_DURATION
            curve = motion.EASE_STANDARD_DECELERATE
            self._motion_offset = 8.0
        else:
            duration = motion.REDUCED_FADE_DURATION
            curve = motion.EASE_STANDARD
            self._motion_offset = 0.0
        motion.configure_animation(
            self._progress_anim,
            duration,
            curve,
            reduced_fade=True,
        )
        self._progress_anim.setStartValue(0.0)
        self._progress_anim.setEndValue(1.0)
        self._apply_progress(0.0)
        self._progress_anim.start()
        self.ok_button.setFocus(Qt.FocusReason.TabFocusReason)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        scrim = QColor(self._theme.scrim)
        scrim.setAlpha(int(round(82 * self._progress)))
        clip = QPainterPath()
        clip.addRoundedRect(
            QRectF(self.rect()), SHAPE_EXTRA_LARGE, SHAPE_EXTRA_LARGE
        )
        painter.setClipPath(clip)
        painter.fillRect(self.rect(), scrim)
        painter.setClipping(False)

        painter.setOpacity(self._progress)
        panel = QRectF(self.panel.geometry())
        paint_elevation(painter, panel, SHAPE_EXTRA_LARGE, self._theme, level=3)
        paint_surface(
            painter,
            panel,
            self._theme.surface_container_high,
            SHAPE_EXTRA_LARGE,
        )
        painter.setOpacity(1.0)
        painter.end()

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            if not self.panel.geometry().contains(event.position().toPoint()):
                self.close_overlay()
            event.accept()
            return
        super().mousePressEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        if event.key() == Qt.Key.Key_Escape:
            self.close_overlay()
            event.accept()
            return
        super().keyPressEvent(event)

    def close_overlay(self) -> None:
        if self._closing:
            return
        if not self.isVisible():
            self.hide()
            self.deleteLater()
            return
        self._closing = True
        self._progress_anim.stop()
        if motion.animations_enabled():
            duration = motion.DIALOG_EXIT_DURATION
            curve = motion.EASE_STANDARD_ACCELERATE
            self._motion_offset = 4.0
        else:
            duration = motion.REDUCED_FADE_DURATION
            curve = motion.EASE_STANDARD
            self._motion_offset = 0.0
        motion.configure_animation(
            self._progress_anim,
            duration,
            curve,
            reduced_fade=True,
        )
        self._progress_anim.setStartValue(self._progress)
        self._progress_anim.setEndValue(0.0)
        self._progress_anim.start()


# ---------------------------------------------------------------------------
# Settings window
# ---------------------------------------------------------------------------
