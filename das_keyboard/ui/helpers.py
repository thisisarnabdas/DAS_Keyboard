# SPDX-License-Identifier: AGPL-3.0-or-later
"""Small shared UI helpers."""

from __future__ import annotations

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QLabel


def set_label_color(label: QLabel, color: QColor) -> None:
    """Update label text color through the palette without CSS re-polish."""

    palette = label.palette()
    if palette.color(QPalette.ColorRole.WindowText) == color:
        return
    palette.setColor(QPalette.ColorRole.WindowText, color)
    palette.setColor(QPalette.ColorRole.Text, color)
    label.setPalette(palette)
