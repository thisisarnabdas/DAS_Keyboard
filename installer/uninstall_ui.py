# SPDX-License-Identifier: AGPL-3.0-or-later
"""Material 3 PySide6 uninstaller window for DAS Keyboard."""

from __future__ import annotations

import queue
import threading
from pathlib import Path

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QHBoxLayout, QSizePolicy

from m3_ui import (
    M3Button,
    M3InstallerWindow,
    M3MessageDialog,
    M3ProgressBar,
    center_window,
    installer_theme,
    make_label,
)

try:
    from uninstall_app import APP_NAME, uninstall
except ImportError:  # pragma: no cover - package import path
    from .uninstall_app import APP_NAME, uninstall


class UninstallWindow(M3InstallerWindow):
    def __init__(self, target: Path) -> None:
        theme = installer_theme()
        super().__init__(
            theme,
            560,
            400,
            heading=APP_NAME,
            subtitle="Version 1.2 Uninstaller",
            show_minimize=False,
        )
        self.target = Path(target)
        self._uninstalling = False
        self._finished = False
        self._queue: queue.Queue = queue.Queue()
        self._worker_thread: threading.Thread | None = None

        self.question = make_label(
            f"Remove {APP_NAME} from this computer?",
            theme,
            "title_medium",
            theme.on_surface,
        )
        self.detail = make_label(
            "This removes the application, Start Menu and Desktop shortcuts, "
            "bundled font registration and startup entry.",
            theme,
            "body_medium",
            theme.on_surface_variant,
            wrap=True,
        )
        self.status = make_label("", theme, "body_small", theme.on_surface_variant)
        self.status.setFixedHeight(20)
        self.status.setMinimumWidth(0)
        self.status.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed
        )
        self.progress = M3ProgressBar(theme)
        self.progress.setVisible(False)

        self.content_layout.addWidget(self.question)
        self.content_layout.addSpacing(8)
        self.content_layout.addWidget(self.detail)
        self.content_layout.addSpacing(12)
        self.content_layout.addWidget(self.status)
        self.content_layout.addSpacing(4)
        self.content_layout.addWidget(self.progress)
        self.content_layout.addStretch(1)

        footer = QHBoxLayout()
        footer.setContentsMargins(0, 0, 0, 0)
        footer.setSpacing(8)
        footer.addStretch(1)
        self.cancel_button = M3Button("Cancel", theme, "text", self)
        self.uninstall_button = M3Button("Uninstall", theme, "filled", self)
        footer.addWidget(self.cancel_button)
        footer.addWidget(self.uninstall_button)
        self.content_layout.addLayout(footer)

        self.cancel_button.clicked.connect(self.cancel)
        self.uninstall_button.clicked.connect(self._primary_clicked)
        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(50)
        self._poll_timer.timeout.connect(self._poll)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self.cancel_button.setFocus(Qt.FocusReason.TabFocusReason)

    def allow_close(self) -> bool:
        return not self._uninstalling

    def cancel(self) -> None:
        if not self._uninstalling:
            self.request_close()

    def _primary_clicked(self) -> None:
        if self._finished:
            self.request_close()
        elif not self._uninstalling:
            self.start_uninstall()

    def start_uninstall(self) -> None:
        if self._uninstalling or self._finished:
            return
        self._uninstalling = True
        self.cancel_button.setEnabled(False)
        self.uninstall_button.setEnabled(False)
        self.uninstall_button.setText("Uninstalling...")
        self.close_button.setEnabled(False)
        self.status.setText("Removing DAS Keyboard...")
        self.progress.set_value(0.0)
        self.progress.set_indeterminate(True)
        self.progress.setVisible(True)
        self._worker_thread = threading.Thread(
            target=self._worker, daemon=True
        )
        self._worker_thread.start()
        self._poll_timer.start()

    def _worker(self) -> None:
        try:
            uninstall(self.target)
            self._queue.put(("done", 100.0, f"{APP_NAME} has been removed."))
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
            elif kind == "done":
                self._on_done(message)
                return
            elif kind == "error":
                self._on_error(message)
                return

    def _on_done(self, message: str) -> None:
        self._join_worker()
        self._poll_timer.stop()
        self._uninstalling = False
        self._finished = True
        self.progress.set_indeterminate(False)
        self.progress.set_value(100.0)
        self.status.setText(message)
        self.question.setText(f"{APP_NAME} has been removed.")
        self.detail.setText(
            "You can close this window now. Remaining files are cleaned up automatically."
        )
        self.cancel_button.setVisible(False)
        self.close_button.setEnabled(True)
        self.uninstall_button.setText("Close")
        self.uninstall_button.setEnabled(True)
        self.uninstall_button.setFocus(Qt.FocusReason.TabFocusReason)

    def _on_error(self, message: str) -> None:
        self._join_worker()
        self._poll_timer.stop()
        self._uninstalling = False
        self._finished = False
        self.progress.set_indeterminate(False)
        self.progress.set_value(0.0)
        self.progress.setVisible(False)
        self.status.setText("")
        self.cancel_button.setEnabled(True)
        self.close_button.setEnabled(True)
        self.uninstall_button.setText("Uninstall")
        self.uninstall_button.setEnabled(True)
        dialog = M3MessageDialog(
            self, "Uninstall failed", message, self._theme
        )
        center_window(dialog, self)
        dialog.exec()
        self.cancel_button.setFocus(Qt.FocusReason.TabFocusReason)
