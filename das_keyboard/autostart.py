# SPDX-License-Identifier: AGPL-3.0-or-later
"""Windows per-user startup registration (HKCU Run key) for DAS Keyboard.

The app only writes this registry value when the user turns on
"Launch on System Startup" in Settings. Tests mock the registry.
"""

from __future__ import annotations

import sys
from pathlib import Path

try:
    import winreg
except ImportError:  # pragma: no cover - non-Windows
    winreg = None  # type: ignore[assignment]

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "DASKeyboard"


def build_autostart_command() -> str:
    """Command line stored in HKCU Run for this installation."""

    if getattr(sys, "frozen", False):
        return f'"{Path(sys.executable).resolve()}"'
    python = Path(sys.executable).resolve()
    pythonw = python.with_name("pythonw.exe")
    launcher = pythonw if pythonw.is_file() else python
    script = Path(__file__).resolve().parent / "main.py"
    return f'"{launcher}" "{script}"'


def is_enabled(value_name: str = VALUE_NAME) -> bool:
    if winreg is None:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ) as key:
            value, _kind = winreg.QueryValueEx(key, value_name)
            return bool(str(value).strip())
    except OSError:
        return False


def set_enabled(enabled: bool, value_name: str = VALUE_NAME) -> None:
    if winreg is None:
        raise OSError("Windows registry is not available")
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if enabled:
            winreg.SetValueEx(key, value_name, 0, winreg.REG_SZ, build_autostart_command())
        else:
            try:
                winreg.DeleteValue(key, value_name)
            except FileNotFoundError:
                pass
