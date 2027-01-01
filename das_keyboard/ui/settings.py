# SPDX-License-Identifier: AGPL-3.0-or-later
"""Material 3 settings window."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QHBoxLayout, QLabel, QWidget

from ..modes import VOICE_ALLOWED_KEYS
from ..theme import (
    SHAPE_SMALL,
    Theme,
    blend,
    draw_icon,
    m3_font,
    paint_focus_ring,
)
from .controls import M3Switch, SegmentedControl
from .dialogs import M3Dialog
from .helpers import set_label_color
from .select import M3ComboBox


class _HotkeyRow(QWidget):
    changed = Signal()

    def __init__(
        self,
        caption: str,
        icon_name: str,
        theme: Theme,
        letter: str,
        parent=None,
        *,
        prefix: str = "Right Ctrl +",
        items: list[str] | None = None,
        value_labels: dict[str, str] | None = None,
    ) -> None:
        super().__init__(parent)
        self._theme = theme
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 0, 16, 0)
        layout.setSpacing(16)
        self._icon_name = icon_name
        self.icon_holder = QWidget(self)
        self.icon_holder.setFixedSize(24, 24)
        self.icon_holder.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.icon_holder.paintEvent = self._paint_icon  # type: ignore[method-assign]
        layout.addWidget(self.icon_holder)
        self.label = QLabel(caption, self)
        self.label.setFont(m3_font("body_large"))
        layout.addWidget(self.label)
        layout.addStretch(1)
        self.prefix = QLabel(prefix, self)
        self.prefix.setFont(m3_font("body_medium"))
        layout.addWidget(self.prefix)
        self._items = list(items) if items is not None else [str(d) for d in range(10)]
        labels = value_labels or {}
        self._display_to_value = {
            display: labels.get(display, display.upper()) for display in self._items
        }
        self._value_to_display = {
            value: display for display, value in self._display_to_value.items()
        }
        self.combo = M3ComboBox(theme, self)
        self.combo.addItems(self._items)
        self.set_letter(letter)
        self.combo.setFixedSize(84, 44)
        self.combo.setAccessibleName(caption)
        self.combo.currentTextChanged.connect(lambda _text: self.changed.emit())
        layout.addWidget(self.combo)
        self.setFixedHeight(48)

    def _paint_icon(self, event) -> None:
        painter = QPainter(self.icon_holder)
        draw_icon(painter, self._icon_name, QRectF(0, 0, 24, 24), self._theme.on_surface_variant, 2.0)
        painter.end()

    def letter(self) -> str:
        text = self.combo.currentText()
        return self._display_to_value.get(text, text.upper())

    def set_letter(self, letter: str) -> None:
        value = letter.upper()
        display = self._value_to_display.get(value, value)
        self.combo.blockSignals(True)
        self.combo.setCurrentText(display)
        self.combo.blockSignals(False)

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        set_label_color(self.label, theme.on_surface)
        set_label_color(self.prefix, theme.on_surface_variant)
        self.combo.set_theme(theme)
        self.icon_holder.update()


class _AboutRow(QWidget):
    clicked = Signal()

    def __init__(self, label: str, theme: Theme, parent=None) -> None:
        super().__init__(parent)
        self._label = label
        self._theme = theme
        self._hover = False
        self._pressed = False
        self.setFixedHeight(48)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName(label)

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.update()

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self.update()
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

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.setFocus(Qt.FocusReason.MouseFocusReason)
            self._pressed = True
            self.update()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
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
        rect = QRectF(self.rect())
        focused = self.hasFocus()
        if self._hover or self._pressed or focused:
            if self._pressed or focused:
                weight = 0.10
            else:
                weight = 0.08
            layer = blend(self._theme.surface_container_high, self._theme.on_surface, weight)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(layer)
            painter.drawRoundedRect(rect, SHAPE_SMALL, SHAPE_SMALL)
        draw_icon(
            painter,
            "info",
            QRectF(16, rect.center().y() - 12, 24, 24),
            self._theme.on_surface_variant,
            2.0,
        )
        painter.setFont(m3_font("body_large"))
        painter.setPen(self._theme.on_surface)
        painter.drawText(
            QRectF(56, 0, self.width() - 72, self.height()),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            self._label,
        )
        if focused:
            ring = rect.adjusted(3.0, 3.0, -3.0, -3.0)
            paint_focus_ring(painter, ring, SHAPE_SMALL, self._theme)
        painter.end()


class SettingsWindow(M3Dialog):
    launch_on_startup_changed = Signal(bool)
    hotkeys_changed = Signal(str, str, str, str, str, str, str)
    appearance_changed = Signal(str)
    about_requested = Signal()

    def __init__(self, theme: Theme, settings, hotkeys: dict, autostart_enabled: bool, parent=None) -> None:
        super().__init__(
            "DAS Keyboard Settings",
            theme,
            show_minimize=False,
            icon_name="settings",
            parent=parent,
        )
        self._theme = theme
        self._syncing = True
        self.setFixedWidth(600)
        self.body.setSpacing(0)

        self.startup_switch = self._add_toggle_row("power", "Launch on System Startup", bool(autostart_enabled))

        self._add_section_label("Shortcuts")
        self.classic_row = _HotkeyRow(
            "Classic Hotkey", "keyboard", theme, hotkeys.get("classic", "1"), self
        )
        self.unicode_row = _HotkeyRow(
            "Unicode Hotkey", "keyboard", theme, hotkeys.get("unicode", "2"), self
        )
        self.english_row = _HotkeyRow(
            "English Hotkey", "keyboard", theme, hotkeys.get("english", "3"), self
        )
        self.voice_row = _HotkeyRow(
            "Voice Typing Hotkey",
            "mic",
            theme,
            hotkeys.get("voice", "WIN"),
            self,
            prefix="Ctrl +",
            items=["Win", *VOICE_ALLOWED_KEYS],
            value_labels={"Win": "WIN"},
        )
        self.voice_row.combo.setFixedWidth(104)
        self.converter_row = _HotkeyRow(
            "Converter Hotkey", "swap", theme, hotkeys.get("converter", "4"), self
        )
        self.viewer_row = _HotkeyRow(
            "Layout Viewer Hotkey", "keyboard", theme, hotkeys.get("viewer", "5"), self
        )
        self.settings_row = _HotkeyRow(
            "Settings Hotkey", "settings", theme, hotkeys.get("settings", "6"), self
        )
        self._hotkey_rows = (
            self.classic_row,
            self.unicode_row,
            self.english_row,
            self.voice_row,
            self.converter_row,
            self.viewer_row,
            self.settings_row,
        )
        for row in self._hotkey_rows:
            self.body.addWidget(row)
            row.changed.connect(self._emit_hotkeys)

        self._add_section_label("Appearance")
        current_appearance = getattr(settings, "appearance", "dark")
        appearance_row = QHBoxLayout()
        appearance_row.setContentsMargins(16, 0, 16, 0)
        appearance_row.setSpacing(16)
        self.appearance_widget = QWidget(self)
        self.appearance_widget.setLayout(appearance_row)
        self.appearance_widget.setFixedHeight(48)
        self.appearance_icon = QWidget(self.appearance_widget)
        self.appearance_icon.setFixedSize(24, 24)
        self.appearance_icon.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.appearance_icon.paintEvent = lambda event: self._paint_row_icon(self.appearance_icon, "palette")
        appearance_row.addWidget(self.appearance_icon)
        self.appearance_label = QLabel("Theme", self.appearance_widget)
        self.appearance_label.setFont(m3_font("body_large"))
        appearance_row.addWidget(self.appearance_label)
        appearance_row.addStretch(1)
        self.appearance_segment = SegmentedControl(
            [("light", "Light"), ("dark", "Dark")], theme, current_appearance, self.appearance_widget
        )
        self.appearance_segment.setFixedWidth(190)
        appearance_row.addWidget(self.appearance_segment)
        self.appearance_segment.changed.connect(self.appearance_changed.emit)
        self.body.addWidget(self.appearance_widget)

        self.about_row = _AboutRow("About DAS Keyboard", theme, self)
        self.about_row.clicked.connect(self.about_requested.emit)
        self.body.addSpacing(4)
        self.body.addWidget(self.about_row)

        self.startup_switch.toggled.connect(self.launch_on_startup_changed.emit)

        self._label_widgets = [self.appearance_label]
        self.set_theme(theme)
        self._syncing = False
        self.adjustSize()

    def _add_section_label(self, text: str) -> None:
        label = QLabel(text, self)
        label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        label.setMinimumHeight(28)
        label.setContentsMargins(16, 0, 0, 0)
        label.setFont(m3_font("label_large"))
        self.body.addSpacing(4)
        self.body.addWidget(label)
        if not hasattr(self, "_section_labels"):
            self._section_labels = []
        self._section_labels.append(label)

    def _paint_row_icon(self, widget: QWidget, name: str) -> None:
        painter = QPainter(widget)
        draw_icon(painter, name, QRectF(0, 0, 24, 24), self._theme.on_surface_variant, 2.0)
        painter.end()

    def _add_toggle_row(self, icon_name: str, caption: str, checked: bool) -> M3Switch:
        row = QWidget(self)
        layout = QHBoxLayout(row)
        layout.setContentsMargins(16, 0, 16, 0)
        layout.setSpacing(16)
        icon_holder = QWidget(row)
        icon_holder.setFixedSize(24, 24)
        icon_holder.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        icon_holder.paintEvent = lambda event, w=icon_holder, n=icon_name: self._paint_row_icon(w, n)
        layout.addWidget(icon_holder)
        label = QLabel(caption, row)
        label.setFont(m3_font("body_large"))
        layout.addWidget(label)
        layout.addStretch(1)
        switch = M3Switch(self._theme, checked=checked, parent=row)
        switch.setAccessibleName(caption)
        layout.addWidget(switch)
        row.setFixedHeight(48)
        self.body.addWidget(row)
        if not hasattr(self, "_toggle_labels"):
            self._toggle_labels = []
        self._toggle_labels.append(label)
        return switch

    def _emit_hotkeys(self) -> None:
        if not self._syncing:
            self.hotkeys_changed.emit(
                self.classic_row.letter(),
                self.unicode_row.letter(),
                self.english_row.letter(),
                self.voice_row.letter(),
                self.converter_row.letter(),
                self.viewer_row.letter(),
                self.settings_row.letter(),
            )

    # State sync
    def set_state(self, settings, hotkeys: dict, autostart_enabled: bool) -> None:
        self._syncing = True
        try:
            self.startup_switch.setChecked(bool(autostart_enabled))
            self._set_row_hotkeys(hotkeys)
            self.appearance_segment.set_current(getattr(settings, "appearance", "dark"))
        finally:
            self._syncing = False

    def _set_row_hotkeys(self, hotkeys: dict) -> None:
        self.classic_row.set_letter(hotkeys.get("classic", "1"))
        self.unicode_row.set_letter(hotkeys.get("unicode", "2"))
        self.english_row.set_letter(hotkeys.get("english", "3"))
        self.voice_row.set_letter(hotkeys.get("voice", "WIN"))
        self.converter_row.set_letter(hotkeys.get("converter", "4"))
        self.viewer_row.set_letter(hotkeys.get("viewer", "5"))
        self.settings_row.set_letter(hotkeys.get("settings", "6"))

    def set_hotkeys(self, hotkeys: dict) -> None:
        self._syncing = True
        try:
            self._set_row_hotkeys(hotkeys)
        finally:
            self._syncing = False

    def set_startup(self, enabled: bool) -> None:
        self._syncing = True
        try:
            self.startup_switch.setChecked(bool(enabled))
        finally:
            self._syncing = False

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        super().set_theme(theme)
        for label in getattr(self, "_toggle_labels", []):
            set_label_color(label, theme.on_surface)
        for widget in self._label_widgets:
            set_label_color(widget, theme.on_surface)
        for label in getattr(self, "_section_labels", []):
            set_label_color(label, theme.primary)
        if hasattr(self, "classic_row"):
            for row in self._hotkey_rows:
                row.set_theme(theme)
            self.appearance_segment.set_theme(theme)
            self.about_row.set_theme(theme)
            self.startup_switch.set_theme(theme)
            self.appearance_icon.update()
        self.update()

    def focus_first(self) -> None:
        # Keep initial focus on the dialog itself so the startup switch does
        # not open with a focus ring or halo until keyboard navigation starts.
        self.setFocus(Qt.FocusReason.OtherFocusReason)
