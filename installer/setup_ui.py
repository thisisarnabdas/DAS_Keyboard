# SPDX-License-Identifier: AGPL-3.0-or-later
"""Material 3 PySide6 installer window for DAS Keyboard."""

from __future__ import annotations

import queue
import subprocess
import threading
from pathlib import Path

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QHBoxLayout, QSizePolicy

from font_install import install_fonts, locate_fonts_dir, locate_unicode_fonts_dir
from m3_ui import (
    M3Button,
    M3CheckBox,
    M3InstallerWindow,
    M3MessageDialog,
    M3OutlinedField,
    M3ProgressBar,
    center_window,
    installer_theme,
    make_label,
)

try:
    from setup_app import (
        APP_NAME,
        APP_VERSION,
        create_shortcuts,
        default_install_dir,
        install_files,
        register_uninstall,
    )
except ImportError:  # pragma: no cover - package import path
    from .setup_app import (
        APP_NAME,
        APP_VERSION,
        create_shortcuts,
        default_install_dir,
        install_files,
        register_uninstall,
    )


class SetupWindow(M3InstallerWindow):
    def __init__(self, *, target: Path | None = None) -> None:
        theme = installer_theme()
        super().__init__(
            theme,
            600,
            520,
            heading=APP_NAME,
            subtitle=f"Version {APP_VERSION} Installer",
            show_minimize=True,
        )
        self.target = Path(target) if target is not None else default_install_dir()
        self._installing = False
        self._finished = False
        self._queue: queue.Queue = queue.Queue()
        self._worker_thread: threading.Thread | None = None

        self.intro = make_label(
            f"Install {APP_NAME} for your Windows account.",
            theme,
            "body_large",
            theme.on_surface,
        )
        self.path_field = M3OutlinedField(
            "Install location", str(self.target), theme
        )
        self.desktop_check = M3CheckBox(
            "Create a Desktop shortcut", theme, checked=True
        )
        self.launch_check = M3CheckBox(
            "Launch DAS Keyboard after setup", theme, checked=True
        )
        self.status = make_label("", theme, "body_small", theme.on_surface_variant)
        self.status.setFixedHeight(20)
        self.status.setMinimumWidth(0)
        self.status.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed
        )
        self.progress = M3ProgressBar(theme)
        self.progress.setVisible(False)

        self.content_layout.addWidget(self.intro)
        self.content_layout.addSpacing(12)
        self.content_layout.addWidget(self.path_field)
        self.content_layout.addSpacing(8)
        self.content_layout.addWidget(self.desktop_check)
        self.content_layout.addWidget(self.launch_check)
        self.content_layout.addSpacing(8)
        self.content_layout.addWidget(self.status)
        self.content_layout.addSpacing(4)
        self.content_layout.addWidget(self.progress)
        self.content_layout.addStretch(1)

        footer = QHBoxLayout()
        footer.setContentsMargins(0, 0, 0, 0)
        footer.setSpacing(8)
        footer.addStretch(1)
        self.cancel_button = M3Button("Cancel", theme, "text", self)
        self.install_button = M3Button("Install", theme, "filled", self)
        footer.addWidget(self.cancel_button)
        footer.addWidget(self.install_button)
        self.content_layout.addLayout(footer)

        self.cancel_button.clicked.connect(self.cancel)
        self.install_button.clicked.connect(self._primary_clicked)
        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(50)
        self._poll_timer.timeout.connect(self._poll)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self.install_button.setFocus(Qt.FocusReason.TabFocusReason)

    def allow_close(self) -> bool:
        return not self._installing

    def cancel(self) -> None:
        if not self._installing:
            self.request_close()

    def _primary_clicked(self) -> None:
        if self._finished:
            self.finish()
        elif not self._installing:
            self.start_install()

    def start_install(self) -> None:
        if self._finished or self._installing:
            return
        self._installing = True
        self.cancel_button.setEnabled(False)
        self.install_button.setEnabled(False)
        self.install_button.setText("Installing...")
        self.desktop_check.setEnabled(False)
        self.launch_check.setEnabled(False)
        self.close_button.setEnabled(False)
        if self.minimize_button is not None:
            self.minimize_button.setEnabled(False)
        self.status.setText("Starting installation...")
        self.progress.set_value(0.0)
        self.progress.setVisible(True)
        desktop = bool(self.desktop_check.isChecked())
        self._worker_thread = threading.Thread(
            target=self._worker, args=(desktop,), daemon=True
        )
        self._worker_thread.start()
        self._poll_timer.start()

    def _worker(self, desktop: bool) -> None:
        try:
            def progress(percent: float, message: str) -> None:
                self._queue.put(("progress", percent, message))

            info = install_files(self.target, progress)
            size_bytes = int(info["size_bytes"])
            self._queue.put(("progress", 95.5, "Installing bundled fonts..."))
            install_fonts(
                locate_fonts_dir(self.target),
                unicode_source_dir=locate_unicode_fonts_dir(self.target),
                systemwide=True,
            )
            self._queue.put(("progress", 96.5, "Creating shortcuts..."))
            create_shortcuts(self.target, desktop=desktop)
            self._queue.put(("progress", 97.5, "Registering uninstaller..."))
            register_uninstall(self.target, size_bytes)
            self._queue.put(("done", 100.0, f"{APP_NAME} is installed."))
        except Exception as exc:
            self._queue.put(("error", 0.0, f"{type(exc).__name__}: {exc}"))

    def _join_worker(self) -> None:
        thread = self._worker_thread
        if (
            thread is not None
            and thread.is_alive()
            and thread is not threading.current_thread()
        ):
            thread.join(timeout=1.0)
        self._worker_thread = None

    def _poll(self) -> None:
        while True:
            try:
                kind, percent, message = self._queue.get_nowait()
            except queue.Empty:
                break
            if kind == "progress":
                self.status.setText(message)
                self.progress.set_value(percent)
            elif kind == "done":
                self._on_done(message)
                return
            elif kind == "error":
                self._on_error(message)
                return

    def _on_done(self, message: str) -> None:
        self._join_worker()
        self._poll_timer.stop()
        self._installing = False
        self._finished = True
        self.progress.set_value(100.0)
        self.status.setText(message)
        self.cancel_button.setVisible(False)
        self.launch_check.setEnabled(True)
        self.close_button.setEnabled(True)
        if self.minimize_button is not None:
            self.minimize_button.setEnabled(True)
        self.install_button.setText("Finish")
        self.install_button.setEnabled(True)
        self.install_button.setFocus(Qt.FocusReason.TabFocusReason)

    def _on_error(self, message: str) -> None:
        self._join_worker()
        self._poll_timer.stop()
        self._installing = False
        self._finished = False
        self.progress.setVisible(False)
        self.progress.set_value(0.0)
        self.status.setText("")
        self.desktop_check.setEnabled(True)
        self.launch_check.setEnabled(True)
        self.cancel_button.setEnabled(True)
        self.close_button.setEnabled(True)
        if self.minimize_button is not None:
            self.minimize_button.setEnabled(True)
        self.install_button.setText("Install")
        self.install_button.setEnabled(True)
        dialog = M3MessageDialog(
            self, "Installation failed", message, self._theme
        )
        center_window(dialog, self)
        dialog.exec()
        self.install_button.setFocus(Qt.FocusReason.TabFocusReason)

    def finish(self) -> None:
        if self._finished and self.launch_check.isChecked():
            exe = self.target / "DAS Keyboard.exe"
            if exe.is_file():
                try:
                    subprocess.Popen(
                        [str(exe)], cwd=str(self.target), close_fds=True
                    )
                except OSError:
                    pass
        self.request_close()
