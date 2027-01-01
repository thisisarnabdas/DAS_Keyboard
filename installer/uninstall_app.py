# SPDX-License-Identifier: AGPL-3.0-or-later
"""DAS Keyboard Windows uninstaller."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import winreg
from pathlib import Path

from font_install import remove_fonts

APP_NAME = "DAS Keyboard"
UNINSTALL_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\DASKeyboard"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
STARTUP_APPROVED_KEY = (
    r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"
)
AUTOSTART_NAMES = {"daskeyboard", "das keyboard"}
MARKER = ".das_keyboard_install"
CREATE_NO_WINDOW = 0x08000000


def stop_running_apps(target: Path) -> None:
    """Stop DAS Keyboard processes launched from the installation being removed."""

    script = r"""
$sep = [System.IO.Path]::DirectorySeparatorChar
$target = [System.IO.Path]::GetFullPath($env:DAS_TARGET_DIR).TrimEnd($sep) + $sep
Get-CimInstance Win32_Process | Where-Object {
    $_.Name -ieq 'DAS Keyboard.exe' -and $_.ExecutablePath -and
    $_.ExecutablePath.StartsWith($target, [System.StringComparison]::OrdinalIgnoreCase)
} | ForEach-Object {
    Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
}
"""
    env = os.environ.copy()
    env["DAS_TARGET_DIR"] = str(target)
    try:
        subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-Command",
                script,
            ],
            env=env,
            creationflags=CREATE_NO_WINDOW,
            check=False,
            timeout=20,
        )
    except Exception:
        pass


def remove_autostart() -> None:
    """Remove the HKCU Run startup entry and its Startup Apps approval state."""

    for key_path in (RUN_KEY, STARTUP_APPROVED_KEY):
        try:
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                key_path,
                0,
                winreg.KEY_READ | winreg.KEY_SET_VALUE,
            ) as key:
                matches: list[str] = []
                index = 0
                while True:
                    try:
                        name, _value, _kind = winreg.EnumValue(key, index)
                        index += 1
                    except OSError:
                        break
                    if str(name).strip().casefold() in AUTOSTART_NAMES:
                        matches.append(name)
                for name in matches:
                    try:
                        winreg.DeleteValue(key, name)
                    except OSError:
                        pass
        except OSError:
            pass


def remove_shortcuts() -> None:
    script = r"""
$paths = @()
$programs = [Environment]::GetFolderPath('Programs')
if ($programs) { $paths += (Join-Path $programs 'DAS Keyboard.lnk') }
$desktop = [Environment]::GetFolderPath('Desktop')
if ($desktop) { $paths += (Join-Path $desktop 'DAS Keyboard.lnk') }
foreach ($path in $paths) {
    if (Test-Path -LiteralPath $path) {
        Remove-Item -LiteralPath $path -Force -ErrorAction SilentlyContinue
    }
}
"""
    try:
        subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-Command",
                script,
            ],
            creationflags=CREATE_NO_WINDOW,
            check=False,
            timeout=30,
        )
    except Exception:
        pass


def remove_registry_entry() -> None:
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY)
    except OSError:
        pass


def schedule_directory_removal(target: Path) -> None:
    if not (target / MARKER).is_file():
        return
    escaped = str(target).replace("'", "''")
    script = (
        f"$target = '{escaped}'; "
        "for ($i = 0; $i -lt 40; $i++) { "
        "Start-Sleep -Milliseconds 250; "
        "if (-not (Test-Path -LiteralPath $target)) { break }; "
        "Remove-Item -LiteralPath $target -Recurse -Force -ErrorAction SilentlyContinue "
        "}"
    )
    try:
        subprocess.Popen(
            [
                "powershell.exe",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-WindowStyle",
                "Hidden",
                "-Command",
                script,
            ],
            creationflags=CREATE_NO_WINDOW,
            close_fds=True,
        )
    except Exception:
        pass


def uninstall(target: Path) -> None:
    stop_running_apps(target)
    remove_autostart()
    try:
        remove_fonts(systemwide=True)
    except OSError:
        pass
    try:
        remove_fonts()
    except OSError:
        pass
    remove_shortcuts()
    remove_registry_entry()
    schedule_directory_removal(target)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--silent", action="store_true")
    parser.add_argument("--smoke-test", action="store_true")
    args, _unknown = parser.parse_known_args(argv)
    target = Path(sys.executable).resolve().parent

    if args.silent:
        uninstall(target)
        return 0

    from PySide6.QtCore import QTimer
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication

    from m3_ui import bundle_asset, center_window
    from uninstall_ui import UninstallWindow

    app = QApplication.instance() or QApplication([APP_NAME, "Uninstall"])
    app.setStyle("Fusion")
    icon_path = bundle_asset("das_keyboard.ico")
    if icon_path.is_file():
        app.setWindowIcon(QIcon(str(icon_path)))
    window = UninstallWindow(target)
    center_window(window)
    window.show()
    if args.smoke_test:
        QTimer.singleShot(420, window.request_close)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
