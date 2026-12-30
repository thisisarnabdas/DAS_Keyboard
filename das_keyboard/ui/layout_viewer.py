# SPDX-License-Identifier: AGPL-3.0-or-later
"""Material 3 virtual keyboard layout viewer."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QPainter, QPen, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QWidget

from ..theme import (
    SHAPE_SMALL,
    Theme,
    bn_font,
    classic_font,
    m3_font,
)
from .controls import SegmentedControl
from .dialogs import M3Dialog
from .helpers import set_label_color


_KEY_ROWS = (
    [("1", 49), ("2", 50), ("3", 51), ("4", 52), ("5", 53), ("6", 54), ("7", 55), ("8", 56), ("9", 57), ("0", 48), ("-", 189), ("=", 187)],
    [("Q", 81), ("W", 87), ("E", 69), ("R", 82), ("T", 84), ("Y", 89), ("U", 85), ("I", 73), ("O", 79), ("P", 80), ("[", 219), ("]", 221), ("\\", 220)],
    [("A", 65), ("S", 83), ("D", 68), ("F", 70), ("G", 71), ("H", 72), ("J", 74), ("K", 75), ("L", 76), (";", 186), ("'", 222)],
    [("Z", 90), ("X", 88), ("C", 67), ("V", 86), ("B", 66), ("N", 78), ("M", 77), (",", 188), (".", 190), ("/", 191)],
)


class KeyboardCanvas(QWidget):
    """Cached Material 3 on-screen layout map for Unicode or Classic."""

    def __init__(self, theme: Theme, layout, layout_name: str, parent=None) -> None:
        super().__init__(parent)
        self._theme = theme
        self._layout = layout
        self._layout_name = layout_name
        self._cache: QPixmap | None = None
        self._cache_key = None
        self._stable_cache: dict[tuple, QPixmap] = {}
        self.setMinimumSize(480, 300)

    def set_content(self, theme: Theme, layout, layout_name: str) -> None:
        unchanged = (
            theme.key == self._theme.key
            and layout_name == self._layout_name
            and layout is self._layout
        )
        self._theme = theme
        self._layout = layout
        self._layout_name = layout_name
        if unchanged:
            return
        self._cache = None
        self._cache_key = None
        self.update()

    def resizeEvent(self, event) -> None:  # noqa: N802
        self._cache = None
        super().resizeEvent(event)

    def _render_cache(self) -> None:
        dpr = max(1.0, self.devicePixelRatioF())
        width, height = max(1, self.width()), max(1, self.height())
        pixmap = QPixmap(int(width * dpr), int(height * dpr))
        pixmap.setDevicePixelRatio(dpr)
        pixmap.fill(Qt.GlobalColor.transparent)
        p = QPainter(pixmap)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        t = self._theme
        layout = self._layout

        side = 12.0
        gap = 4.0
        key_h = 54.0
        row_gap = 10.0
        max_cols = max(len(row) for row in _KEY_ROWS)
        key_w = (width - side * 2 - gap * (max_cols - 1)) / max_cols
        offsets = (0.0, 0.0, 8.0, 18.0)
        bangla = self._layout_name == "unicode"
        shift_color = t.primary if bangla else t.tertiary

        for row_index, row in enumerate(_KEY_ROWS):
            y = 6.0 + row_index * (key_h + row_gap)
            x0 = side + offsets[row_index]
            for col, (cap, vk) in enumerate(row):
                x = x0 + col * (key_w + gap)
                rect = QRectF(x, y, key_w, key_h)
                mapping = layout.keys.get(vk)
                mapped = mapping is not None
                if mapped:
                    p.setPen(QPen(t.outline_variant, 1.0))
                    p.setBrush(t.surface_container_highest)
                else:
                    p.setPen(QPen(t.outline_variant, 1.0))
                    p.setBrush(t.surface_container)
                p.drawRoundedRect(rect, SHAPE_SMALL, SHAPE_SMALL)

                p.setFont(m3_font("label_small"))
                p.setPen(t.on_surface_variant)
                p.drawText(
                    QRectF(rect.left() + 5, rect.top() + 3, rect.width() - 8, 12),
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                    cap,
                )

                if not mapped:
                    continue
                if mapping.shift:
                    shift_font = bn_font(10, 500) if bangla else classic_font(10, 500)
                    p.setFont(shift_font)
                    p.setPen(shift_color)
                    p.drawText(
                        QRectF(rect.left() + 2, rect.top() + 3, rect.width() - 6, 12),
                        Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                        mapping.shift,
                    )

                normal = mapping.normal
                size = 15 if len(normal) == 1 else 12
                font = bn_font(size, 500) if bangla else classic_font(size, 500)
                p.setFont(font)
                p.setPen(t.on_surface)
                p.drawText(
                    rect.adjusted(2, 18, -2, -4),
                    Qt.AlignmentFlag.AlignCenter,
                    normal,
                )

        p.end()
        self._cache = pixmap
        self._cache_key = (width, height, dpr, t.key, self._layout_name)
        if "~" not in t.key:
            self._stable_cache[self._cache_key] = pixmap
            while len(self._stable_cache) > 4:
                self._stable_cache.pop(next(iter(self._stable_cache)))

    def paintEvent(self, event) -> None:  # noqa: N802
        dpr = max(1.0, self.devicePixelRatioF())
        key = (self.width(), self.height(), dpr, self._theme.key, self._layout_name)
        if self._cache is None or self._cache_key != key:
            cached = self._stable_cache.get(key)
            if cached is not None:
                self._cache = cached
                self._cache_key = key
            else:
                self._render_cache()
        painter = QPainter(self)
        if self._cache is not None:
            painter.drawPixmap(0, 0, self._cache)
        painter.end()


class LayoutViewerWindow(M3Dialog):
    def __init__(self, theme: Theme, layouts: dict, initial_mode: str = "unicode", parent=None) -> None:
        super().__init__("Virtual Layout Viewer", theme, icon_name="keyboard", parent=parent)
        self._layouts = layouts
        self.setFixedSize(600, 560)

        top_row = QHBoxLayout()
        self.caption = QLabel("Inspect the physical key map.", self)
        self.caption.setFont(m3_font("body_medium"))
        top_row.addWidget(self.caption)
        top_row.addStretch(1)
        self.segmented = SegmentedControl(
            [("unicode", "Unicode"), ("classic", "Classic")], theme, "unicode", self
        )
        self.segmented.setFixedWidth(190)
        top_row.addWidget(self.segmented)
        self.body.addLayout(top_row)

        self.canvas = KeyboardCanvas(theme, layouts["unicode"], "unicode", self)
        self.body.addWidget(self.canvas, 1)

        self.legend = QLabel("Large label: normal key output   •   Upper right: Shift output", self)
        self.legend.setFont(m3_font("label_medium"))
        self.body.addWidget(self.legend)

        self.segmented.changed.connect(self.set_view_mode)
        self.set_theme(theme)
        self.set_view_mode("classic" if initial_mode == "classic" else "unicode")

    @property
    def view_mode(self) -> str:
        return self.segmented.current()

    def set_view_mode(self, mode: str) -> None:
        mode = "classic" if mode == "classic" else "unicode"
        self.segmented.set_current(mode)
        self.canvas.set_content(self._theme, self._layouts[mode], mode)

    def set_theme(self, theme: Theme) -> None:
        super().set_theme(theme)
        set_label_color(self.caption, theme.on_surface_variant)
        set_label_color(self.legend, theme.on_surface_variant)
        self.segmented.set_theme(theme)
        if hasattr(self, "canvas"):
            self.canvas.set_content(theme, self._layouts[self.view_mode], self.view_mode)
