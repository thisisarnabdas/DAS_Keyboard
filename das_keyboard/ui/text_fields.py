# SPDX-License-Identifier: AGPL-3.0-or-later
"""Material 3 outlined text fields."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QFrame, QPlainTextEdit, QVBoxLayout, QWidget

from ..theme import Theme, m3_font


def text_edit_qss(theme: Theme) -> str:
    return f"""
        QPlainTextEdit {{
            background: transparent;
            color: {theme.on_surface.name()};
            border: none;
            padding: 0;
            selection-background-color: {theme.primary_container.name()};
            selection-color: {theme.on_primary_container.name()};
        }}
        QScrollBar:vertical {{
            background: transparent; width: 8px; margin: 4px 2px 4px 0;
        }}
        QScrollBar::handle:vertical {{
            background: {theme.outline_variant.name()};
            border-radius: 4px; min-height: 24px;
        }}
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
        QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
    """


class _OutlinedInnerEdit(QPlainTextEdit):
    def __init__(self, owner: "OutlinedTextEdit") -> None:
        super().__init__(owner)
        self._owner = owner

    def focusInEvent(self, event) -> None:  # noqa: N802
        super().focusInEvent(event)
        self._owner._sync_placeholder()
        self._owner.update()

    def focusOutEvent(self, event) -> None:  # noqa: N802
        super().focusOutEvent(event)
        self._owner._sync_placeholder()
        self._owner.update()


class OutlinedTextEdit(QWidget):
    """Material 3 outlined text field with floating label and 3dp focus ring."""

    textChanged = Signal()
    RADIUS = 4.0

    def __init__(self, label: str, theme: Theme, parent=None) -> None:
        super().__init__(parent)
        self._label = label
        self._theme = theme
        self._edit = _OutlinedInnerEdit(self)
        self._edit.setFrameShape(QFrame.Shape.NoFrame)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 20, 14, 10)
        layout.setSpacing(0)
        layout.addWidget(self._edit)
        self._edit.textChanged.connect(self._on_text_changed)
        self.set_theme(theme)
        self._sync_placeholder()

    def _on_text_changed(self) -> None:
        self._sync_placeholder()
        self.update()
        self.textChanged.emit()

    def _is_floating(self) -> bool:
        return self._edit.hasFocus() or bool(self._edit.toPlainText())

    def _sync_placeholder(self) -> None:
        self._edit.setPlaceholderText("" if self._is_floating() else self._label)

    def label(self) -> str:
        return self._label

    def set_label(self, label: str) -> None:
        self._label = label
        self._edit.setAccessibleName(label)
        self._sync_placeholder()
        self.update()

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self._edit.setStyleSheet(text_edit_qss(theme))
        palette = self._edit.palette()
        palette.setColor(palette.ColorRole.PlaceholderText, theme.on_surface_variant)
        self._edit.setPalette(palette)
        self._edit.setAccessibleName(self._label)
        self.update()

    def focusInEvent(self, event) -> None:  # noqa: N802
        super().focusInEvent(event)
        self._edit.setFocus(Qt.FocusReason.TabFocusReason)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._edit.setFocus(Qt.FocusReason.MouseFocusReason)
            event.accept()
            return
        super().mousePressEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        theme = self._theme
        focused = self._edit.hasFocus()
        width = self.width()
        height = self.height()
        top = 9.0
        if focused:
            outline = QRectF(1.5, top, width - 3.0, height - top - 1.5)
            pen = QPen(theme.primary, 3.0)
        else:
            outline = QRectF(0.5, top, width - 1.0, height - top - 0.5)
            pen = QPen(theme.outline_variant, 1.0)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(pen)
        painter.drawRoundedRect(outline, self.RADIUS, self.RADIUS)

        if self._is_floating():
            font = m3_font("label_medium")
            metrics = QFontMetricsF(font)
            text_w = metrics.horizontalAdvance(self._label)
            box = QRectF(12.0, top - 8.0, text_w + 8.0, 16.0)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(theme.surface_container_high)
            painter.drawRect(box)
            painter.setFont(font)
            painter.setPen(theme.primary if focused else theme.on_surface_variant)
            painter.drawText(
                box.adjusted(4.0, 0.0, 0.0, 0.0),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                self._label,
            )
        painter.end()

    # Forward the QPlainTextEdit surface used by callers and tests.
    def toPlainText(self) -> str:
        return self._edit.toPlainText()

    def setPlainText(self, text: str) -> None:
        self._edit.setPlainText(text)

    def clear(self) -> None:
        self._edit.clear()

    def setReadOnly(self, read_only: bool) -> None:
        self._edit.setReadOnly(bool(read_only))

    def setFont(self, font) -> None:
        self._edit.setFont(font)

    def setTabChangesFocus(self, enabled: bool) -> None:
        self._edit.setTabChangesFocus(bool(enabled))

    def setLayoutDirection(self, direction) -> None:
        self._edit.setLayoutDirection(direction)

    def setFocus(self, reason=Qt.FocusReason.OtherFocusReason) -> None:
        self._edit.setFocus(reason)

    def hasFocus(self) -> bool:  # noqa: N802
        return self._edit.hasFocus()
