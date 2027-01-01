# SPDX-License-Identifier: AGPL-3.0-or-later
"""Classic/Unicode text converter and PDF/Word file converter window."""

from __future__ import annotations

import os
import threading

from PySide6.QtCore import Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QFontMetricsF
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..converter_logic import convert_file_ui, to_unicode
from ..theme import Theme, bn_font, classic_font, m3_font, ui_font
from .buttons import ActionButton, FilledButton
from .controls import SegmentedControl
from .dialogs import M3Dialog
from .docx_notice import DocxNoticeDialog
from .helpers import set_label_color
from .select import M3ComboBox
from .text_fields import OutlinedTextEdit


class _FilePickerRow(QWidget):
    """Compact file/folder picker row used by the file converter tab."""

    clicked = Signal()

    def __init__(
        self,
        icon_name: str,
        button_text: str,
        value_text: str,
        theme: Theme,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._theme = theme
        self.setFixedHeight(48)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        self.button = ActionButton(icon_name, button_text, theme, self)
        layout.addWidget(self.button)
        self.label = QLabel(value_text, self)
        self.label.setFont(m3_font("body_medium"))
        self.label.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred
        )
        self.label.setToolTip(value_text)
        layout.addWidget(self.label, 1)
        self.button.clicked.connect(self.clicked.emit)

    def set_value(self, value: str) -> None:
        metrics = QFontMetricsF(m3_font("body_medium"))
        self.label.setText(
            metrics.elidedText(value, Qt.TextElideMode.ElideMiddle, 330)
        )
        self.label.setToolTip(value)

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.button.set_theme(theme)
        set_label_color(self.label, theme.on_surface_variant)


class ConverterWindow(M3Dialog):
    _file_finished = Signal(dict)
    _file_failed = Signal(str)
    docx_choice_changed = Signal(str)

    FILE_FORMATS = (
        ("Automatic (DOCX to ODT)", None),
        ("OpenDocument Text (.odt)", "odt"),
        ("Unicode PDF (.pdf)", "pdf"),
        ("Unicode Word (.docx)", "docx"),
    )

    def __init__(
        self,
        theme: Theme,
        parent=None,
        *,
        docx_choice: str = "",
    ) -> None:
        super().__init__(
            "Classic to Unicode Converter", theme, icon_name="swap", parent=parent
        )
        self._updating = False
        self._tab = "text"
        self._converting_file = False
        self._file_status_error = False
        self.selected_file = ""
        self._output_custom = False
        self.output_dir = self._default_output_dir()
        self.last_outputs: dict[str, str] = {}
        self.docx_choice = docx_choice if docx_choice in ("odt", "docx") else ""
        self.docx_dialog: DocxNoticeDialog | None = None
        self.setFixedSize(600, 720)

        self.mode_tabs = SegmentedControl(
            [("text", "Text"), ("files", "Files")], theme, "text", self
        )
        self.mode_tabs.setFixedWidth(190)
        self.mode_tabs.setAccessibleName("Converter mode")
        tabs_row = QHBoxLayout()
        tabs_row.setContentsMargins(0, 0, 0, 0)
        tabs_row.addStretch(1)
        tabs_row.addWidget(self.mode_tabs)
        tabs_row.addStretch(1)
        self.body.addLayout(tabs_row)

        self.stack = QStackedWidget(self)
        self.stack.setFixedHeight(420)

        # Text conversion page (Classic ANSI to Unicode).
        self.text_page = QWidget(self.stack)
        text_layout = QVBoxLayout(self.text_page)
        text_layout.setContentsMargins(0, 0, 0, 0)
        text_layout.setSpacing(12)

        self.source_edit = OutlinedTextEdit(
            "Classic Text (ANSI)", theme, self.text_page
        )
        self.source_edit.setFixedHeight(132)
        self.source_edit.setFont(classic_font(16))

        self.button_row = QHBoxLayout()
        self.convert_button = FilledButton("Convert to Unicode", theme, self.text_page)
        self.button_row.addStretch(1)
        self.button_row.addWidget(self.convert_button)
        self.button_row.addStretch(1)

        self.output_edit = OutlinedTextEdit(
            "Converted Unicode Text", theme, self.text_page
        )
        self.output_edit.setFixedHeight(156)
        self.output_edit.setReadOnly(True)
        self.output_edit.setFont(bn_font(17))

        self.footer = QHBoxLayout()
        self.footer.setSpacing(8)
        self.copy_button = ActionButton("copy", "Copy to Clipboard", theme, self.text_page)
        self.clear_button = ActionButton("trash", "Clear Text", theme, self.text_page)
        self.footer.addWidget(self.copy_button)
        self.footer.addWidget(self.clear_button)
        self.footer.addStretch(1)

        text_layout.addWidget(self.source_edit)
        text_layout.addLayout(self.button_row)
        text_layout.addWidget(self.output_edit)
        text_layout.addLayout(self.footer)

        # File conversion page for PDF and Word (.docx) inputs.
        self.files_page = QWidget(self.stack)
        files_layout = QVBoxLayout(self.files_page)
        files_layout.setContentsMargins(0, 0, 0, 0)
        files_layout.setSpacing(12)

        self.file_picker = _FilePickerRow(
            "file",
            "Choose File",
            "No PDF or Word file selected",
            theme,
            self.files_page,
        )
        self.file_picker.setToolTip("Convert PDF or DOCX files")
        self.output_picker = _FilePickerRow(
            "folder", "Output Folder", self.output_dir, theme, self.files_page
        )

        self.format_combo = M3ComboBox(
            theme, self.files_page, label="Output format"
        )
        self.format_combo.setToolTip(
            "DOCX files convert to ODT by default. Choose DOCX to keep Word format."
        )
        for label, value in self.FILE_FORMATS:
            self.format_combo.addItem(label, value)
        self.format_combo.setFixedSize(280, 64)

        file_button_row = QHBoxLayout()
        file_button_row.addStretch(1)
        self.file_convert_button = FilledButton("Convert File", theme, self.files_page)
        file_button_row.addWidget(self.file_convert_button)
        file_button_row.addStretch(1)

        self.file_status = QLabel(
            "Choose a PDF or Word file to convert.", self.files_page
        )
        self.file_status.setFont(m3_font("body_medium"))
        self.file_status.setWordWrap(True)
        self.file_status.setFixedHeight(48)
        self.file_status.setAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop
        )

        file_footer = QHBoxLayout()
        file_footer.setSpacing(8)
        file_footer.addStretch(1)
        self.open_folder_button = ActionButton(
            "folder", "Open Output Folder", theme, self.files_page
        )
        file_footer.addWidget(self.open_folder_button)

        files_layout.addWidget(self.file_picker)
        files_layout.addWidget(self.output_picker)
        files_layout.addWidget(
            self.format_combo, 0, Qt.AlignmentFlag.AlignLeft
        )
        files_layout.addLayout(file_button_row)
        files_layout.addWidget(self.file_status)
        files_layout.addStretch(1)
        files_layout.addLayout(file_footer)

        self.stack.addWidget(self.text_page)
        self.stack.addWidget(self.files_page)
        self.body.addWidget(self.stack)

        # Shared options for both text and file conversion.
        self.keep_latin_edit = OutlinedTextEdit(
            "Keep English words (optional)", theme, self
        )
        self.keep_latin_edit.setFixedHeight(76)
        self.keep_latin_edit.setFont(ui_font(14))
        self.keep_latin_edit.setToolTip(
            "Words that stay English instead of being read as Classic ANSI key codes. "
            "Text wrapped in ⟦...⟧ markers is also kept."
        )
        self.body.addWidget(self.keep_latin_edit)

        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(110)
        self._debounce.timeout.connect(self.convert_now)

        self.mode_tabs.changed.connect(self._switch_tab)
        self.source_edit.textChanged.connect(self._schedule_convert)
        self.keep_latin_edit.textChanged.connect(self._schedule_convert)
        self.convert_button.clicked.connect(self.convert_now)
        self.copy_button.clicked.connect(self._copy_output)
        self.clear_button.clicked.connect(self._clear)
        self.file_picker.clicked.connect(self._choose_file)
        self.output_picker.clicked.connect(self._choose_output_dir)
        self.file_convert_button.clicked.connect(self._start_file_conversion)
        self.open_folder_button.clicked.connect(self._open_output_folder)
        self._file_finished.connect(self._on_file_finished)
        self._file_failed.connect(self._on_file_failed)

        self.set_theme(theme)
        self._set_edits_fonts()
        self._set_file_status("Choose a PDF or Word file to convert.")
        self.source_edit.setPlainText("Avwg evsjvq Mvb MvB, evsjv Avgvi fvlv")
        self.convert_now()

    @staticmethod
    def _default_output_dir() -> str:
        home = os.path.expanduser("~")
        documents = os.path.join(home, "Documents")
        return documents if os.path.isdir(documents) else home

    def _switch_tab(self, mode: str) -> None:
        self._tab = "files" if mode == "files" else "text"
        self.stack.setCurrentWidget(
            self.files_page if self._tab == "files" else self.text_page
        )

    def _set_edits_fonts(self) -> None:
        self.source_edit.setFont(classic_font(16))
        self.output_edit.setFont(bn_font(17))
        self.source_edit.setLayoutDirection(Qt.LayoutDirection.LeftToRight)

    def set_theme(self, theme: Theme) -> None:
        super().set_theme(theme)
        self._theme = theme
        self.mode_tabs.set_theme(theme)
        self.source_edit.set_theme(theme)
        self.output_edit.set_theme(theme)
        self.convert_button.set_theme(theme)
        self.copy_button.set_theme(theme)
        self.clear_button.set_theme(theme)
        self.keep_latin_edit.set_theme(theme)
        self.file_picker.set_theme(theme)
        self.output_picker.set_theme(theme)
        self.format_combo.set_theme(theme)
        self.file_convert_button.set_theme(theme)
        self.open_folder_button.set_theme(theme)
        if self.docx_dialog is not None:
            self.docx_dialog.set_theme(theme)
        self._apply_file_status_color()
        self.update()

    def set_docx_choice(self, choice: str) -> None:
        self.docx_choice = choice if choice in ("odt", "docx") else ""

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if self.docx_dialog is not None and self.docx_dialog.isVisible():
            self.docx_dialog.setGeometry(self.panel_rect().toRect())

    def _apply_file_status_color(self) -> None:
        color = (
            self._theme.error
            if self._file_status_error
            else self._theme.on_surface_variant
        )
        set_label_color(self.file_status, color)

    def _set_file_status(self, text: str, *, error: bool = False) -> None:
        self._file_status_error = error
        self.file_status.setText(text)
        self.file_status.setToolTip(text)
        self._apply_file_status_color()

    def _schedule_convert(self) -> None:
        if not self._updating:
            self._debounce.start()

    def convert_now(self) -> None:
        self._debounce.stop()
        source = self.source_edit.toPlainText()
        try:
            result = to_unicode(source, self.keep_latin_edit.toPlainText())
        except Exception as exc:  # keep the tool alive on unusual input
            self.output_edit.setPlainText(f"Conversion error: {exc}")
            return
        self.output_edit.setPlainText(result)

    def _copy_output(self) -> None:
        from PySide6.QtWidgets import QApplication

        QApplication.clipboard().setText(self.output_edit.toPlainText())
        self.copy_button.set_label("Copied")
        QTimer.singleShot(1300, lambda: self.copy_button.set_label("Copy to Clipboard"))

    def _clear(self) -> None:
        self._updating = True
        self.source_edit.clear()
        self._updating = False
        self.output_edit.clear()
        self._debounce.stop()

    # ------------------------------------------------------------------
    # PDF / Word file conversion
    # ------------------------------------------------------------------
    def _choose_file(self) -> None:
        if self._converting_file:
            return
        start = (
            os.path.dirname(self.selected_file)
            if self.selected_file
            else os.path.expanduser("~")
        )
        path, _filter = QFileDialog.getOpenFileName(
            self,
            "Choose PDF or Word file",
            start,
            "PDF or Word (*.pdf *.docx)",
        )
        if not path:
            return
        path = os.path.normpath(path)
        if os.path.splitext(path)[1].lower() not in (".pdf", ".docx"):
            self._set_file_status("Choose a .pdf or .docx file.", error=True)
            return
        self.selected_file = path
        self.file_picker.set_value(path)
        if not self._output_custom:
            self.output_dir = os.path.dirname(path) or os.getcwd()
            self.output_picker.set_value(self.output_dir)
        self.format_combo.setCurrentIndex(0)
        self._set_file_status("Choose Convert File to convert it to Unicode.")

    def _choose_output_dir(self) -> None:
        if self._converting_file:
            return
        start = self.output_dir if os.path.isdir(self.output_dir) else os.path.expanduser("~")
        path = QFileDialog.getExistingDirectory(
            self, "Choose Output Folder", start
        )
        if not path:
            return
        self._output_custom = True
        self.output_dir = os.path.normpath(path)
        self.output_picker.set_value(self.output_dir)

    def _format_index(self, value: str) -> int:
        for index in range(self.format_combo.count()):
            if self.format_combo.itemData(index) == value:
                return index
        return -1

    def _select_format(self, value: str) -> None:
        index = self._format_index(value)
        if index >= 0:
            self.format_combo.setCurrentIndex(index)

    def _show_docx_notice(self) -> None:
        if self.docx_dialog is None:
            self.docx_dialog = DocxNoticeDialog(self._theme, self)
            self.docx_dialog.choice_made.connect(self._on_docx_notice_choice)
        self.docx_dialog.setGeometry(self.panel_rect().toRect())
        self.docx_dialog.set_theme(self._theme)
        self.docx_dialog.reset()
        self.docx_dialog.show()
        self.docx_dialog.raise_()

    def _on_docx_notice_choice(self, use_odt: bool, remember: bool) -> None:
        if self._converting_file:
            return
        source = self.selected_file
        if not source or not os.path.isfile(source):
            self._set_file_status("Choose a PDF or Word file first.", error=True)
            return
        if remember:
            choice = "odt" if use_odt else "docx"
            self.docx_choice = choice
            self.docx_choice_changed.emit(choice)
        if use_odt:
            self._select_format("odt")
            output_format = "odt"
        else:
            output_format = "docx"
        self._begin_file_conversion(source, output_format)

    def _begin_file_conversion(
        self, source: str, output_format: str | None
    ) -> None:
        if self._converting_file:
            return
        self._converting_file = True
        self.file_convert_button.set_label("Converting...")
        self._set_file_status("Converting... This can take a while for large files.")
        thread = threading.Thread(
            target=self._file_worker,
            args=(
                source,
                self.output_dir,
                output_format,
                self.keep_latin_edit.toPlainText(),
            ),
            daemon=True,
        )
        self._file_thread = thread
        thread.start()

    def _start_file_conversion(self) -> None:
        if self._converting_file:
            return
        source = self.selected_file
        if not source or not os.path.isfile(source):
            self._set_file_status("Choose a PDF or Word file first.", error=True)
            return
        if not self.output_dir:
            self.output_dir = self._default_output_dir()
            self.output_picker.set_value(self.output_dir)
        output_format = self.format_combo.currentData()
        if not isinstance(output_format, str) or not output_format:
            output_format = None
        if source.lower().endswith(".docx") and output_format == "docx":
            if self.docx_choice == "odt":
                self._select_format("odt")
                output_format = "odt"
            elif self.docx_choice != "docx":
                self._show_docx_notice()
                return
        self._begin_file_conversion(source, output_format)

    def _file_worker(
        self, source: str, output_dir: str, output_format: str | None, keep: str
    ) -> None:
        try:
            written = convert_file_ui(
                source,
                output_dir,
                output_format=output_format,
                keep_words=keep,
            )
            self._file_finished.emit(dict(written))
        except Exception as exc:
            self._file_failed.emit(f"{type(exc).__name__}: {exc}")

    def _join_file_thread(self) -> None:
        thread = getattr(self, "_file_thread", None)
        if (
            thread is not None
            and thread.is_alive()
            and thread is not threading.current_thread()
        ):
            thread.join(timeout=1.0)
        self._file_thread = None

    def _on_file_finished(self, written: dict) -> None:
        self._join_file_thread()
        self._converting_file = False
        self.file_convert_button.set_label("Convert File")
        self.last_outputs = dict(written)
        names = ", ".join(os.path.basename(str(path)) for path in written.values())
        if names:
            self._set_file_status(f"Created: {names}")
        else:
            self._set_file_status("Conversion finished.")

    def _on_file_failed(self, message: str) -> None:
        self._join_file_thread()
        self._converting_file = False
        self.file_convert_button.set_label("Convert File")
        self._set_file_status(f"Conversion failed: {message}", error=True)

    def _open_output_folder(self) -> None:
        folder = self.output_dir
        if folder and os.path.isdir(folder):
            QDesktopServices.openUrl(QUrl.fromLocalFile(folder))
        else:
            self._set_file_status("Output folder does not exist yet.", error=True)


# ---------------------------------------------------------------------------
# Virtual keyboard layout viewer
# ---------------------------------------------------------------------------
_KEY_ROWS = (
    [("1", 49), ("2", 50), ("3", 51), ("4", 52), ("5", 53), ("6", 54), ("7", 55), ("8", 56), ("9", 57), ("0", 48), ("-", 189), ("=", 187)],
    [("Q", 81), ("W", 87), ("E", 69), ("R", 82), ("T", 84), ("Y", 89), ("U", 85), ("I", 73), ("O", 79), ("P", 80), ("[", 219), ("]", 221), ("\\", 220)],
    [("A", 65), ("S", 83), ("D", 68), ("F", 70), ("G", 71), ("H", 72), ("J", 74), ("K", 75), ("L", 76), (";", 186), ("'", 222)],
    [("Z", 90), ("X", 88), ("C", 67), ("V", 86), ("B", 66), ("N", 78), ("M", 77), (",", 188), (".", 190), ("/", 191)],
)
