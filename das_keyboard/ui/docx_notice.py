# SPDX-License-Identifier: AGPL-3.0-or-later
"""Material 3 basic dialog notice shown before keeping a Word (DOCX) file."""

from __future__ import annotations

from PySide6.QtCore import QPoint, QRectF, Qt, QVariantAnimation, Signal
from PySide6.QtGui import (
    QColor,
    QKeyEvent,
    QKeySequence,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QShortcut,
)
from PySide6.QtWidgets import (
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from ..theme import (
    SHAPE_EXTRA_LARGE,
    Theme,
    m3_font,
    paint_elevation,
    paint_surface,
)
from . import motion
from .buttons import TextButton
from .controls import M3CheckBox
from .helpers import set_label_color


class DocxNoticeDialog(QWidget):
    """Material 3 basic modal dialog over the converter window.

    Emits ``choice_made(use_odt, remember)`` when either action is chosen.
    Dismissing with Escape or the scrim closes the notice without converting.
    """

    choice_made = Signal(bool, bool)

    HEADLINE = "Keep this file as DOCX?"
    BODY = (
        "Saving as ODF (.odt) helps your data move between computers and "
        "operating systems without vendor lock-in or license fees. Keeping "
        "DOCX may limit this, and your document may look or behave differently "
        "outside Microsoft Word."
    )
    PANEL_WIDTH = 440

    def __init__(self, theme: Theme, parent) -> None:
        super().__init__(parent)
        self._theme = theme
        self._closing = False
        self._progress = 1.0
        self._motion_offset = 0.0
        self._panel_home = QPoint(0, 0)
        self.setGeometry(parent.panel_rect().toRect())
        self.setAccessibleName(self.HEADLINE)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)

        self._progress_anim = QVariantAnimation(self)
        self._progress_anim.valueChanged.connect(self._on_progress)
        self._progress_anim.finished.connect(self._on_anim_finished)

        self.panel = QWidget(self)
        self.panel.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        layout = QVBoxLayout(self.panel)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(0)
        inner_width = self.PANEL_WIDTH - 48

        self.headline = QLabel(self.HEADLINE, self.panel)
        self.headline.setFont(m3_font("headline_small"))
        self.headline.setWordWrap(True)
        self.headline.setFixedWidth(inner_width)
        self.headline.setAccessibleName(self.HEADLINE)
        layout.addWidget(self.headline)
        layout.addSpacing(16)

        self.body_label = QLabel(self.BODY, self.panel)
        self.body_label.setFont(m3_font("body_medium"))
        self.body_label.setWordWrap(True)
        self.body_label.setFixedWidth(inner_width)
        self.body_label.setAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop
        )
        self.body_label.setAccessibleName(self.BODY)
        layout.addWidget(self.body_label)
        layout.addSpacing(8)

        self.remember_checkbox = M3CheckBox(
            "Remember my choice", theme, False, self.panel
        )
        self.remember_checkbox.setFixedWidth(inner_width)
        layout.addWidget(self.remember_checkbox)
        layout.addSpacing(12)

        action_row = QHBoxLayout()
        action_row.setContentsMargins(0, 0, 0, 0)
        action_row.setSpacing(8)
        action_row.addStretch(1)
        self.use_odt_button = TextButton(
            "Use ODT (Recommended)", theme, self.panel
        )
        self.keep_docx_button = TextButton("Keep DOCX", theme, self.panel)
        action_row.addWidget(self.use_odt_button)
        action_row.addWidget(self.keep_docx_button)
        layout.addLayout(action_row)

        self._panel_effect = QGraphicsOpacityEffect(self.panel)
        self._panel_effect.setOpacity(1.0)
        self.panel.setGraphicsEffect(self._panel_effect)

        self.use_odt_button.clicked.connect(lambda: self._choose(True))
        self.keep_docx_button.clicked.connect(lambda: self._choose(False))
        shortcut = QShortcut(QKeySequence(Qt.Key.Key_Escape), self)
        shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        shortcut.activated.connect(self.close_overlay)

        self.set_theme(theme)
        self._layout_panel()

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        set_label_color(self.headline, theme.on_surface)
        set_label_color(self.body_label, theme.on_surface_variant)
        self.remember_checkbox.set_theme(theme)
        self.use_odt_button.set_theme(theme)
        self.keep_docx_button.set_theme(theme)
        self.update()

    def reset(self) -> None:
        self.remember_checkbox.setChecked(False)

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
        self.use_odt_button.setFocus(Qt.FocusReason.TabFocusReason)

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

    def _choose(self, use_odt: bool) -> None:
        if self._closing:
            return
        remember = self.remember_checkbox.isChecked()
        self.choice_made.emit(use_odt, remember)
        self.close_overlay()

    def close_overlay(self) -> None:
        if self._closing:
            return
        if not self.isVisible():
            self.hide()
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
