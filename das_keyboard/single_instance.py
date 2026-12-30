# SPDX-License-Identifier: AGPL-3.0-or-later
"""Single-instance guard for the DAS Keyboard desktop app."""

from __future__ import annotations

import ctypes
import sys

ERROR_ALREADY_EXISTS = 183


class SingleInstanceGuard:
    """Hold a Windows named mutex for the lifetime of the app process."""

    def __init__(self, name: str = r"Local\DASKeyboard.SingleInstance") -> None:
        self._name = name
        self._handle = None

    def acquire(self) -> bool:
        """Return True if this is the first running instance.

        The second launch gets False and should exit without creating any UI.
        """

        if self._handle is not None:
            return True
        if sys.platform != "win32":
            return True
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        create_mutex = kernel32.CreateMutexW
        create_mutex.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
        create_mutex.restype = ctypes.c_void_p
        close_handle = kernel32.CloseHandle
        close_handle.argtypes = [ctypes.c_void_p]
        close_handle.restype = ctypes.c_bool
        ctypes.set_last_error(0)
        handle = create_mutex(None, False, self._name)
        if not handle:
            return True
        if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
            close_handle(handle)
            return False
        self._handle = handle
        return True

    def release(self) -> None:
        if self._handle is None or sys.platform != "win32":
            self._handle = None
            return
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        close_handle = kernel32.CloseHandle
        close_handle.argtypes = [ctypes.c_void_p]
        close_handle.restype = ctypes.c_bool
        close_handle(self._handle)
        self._handle = None
