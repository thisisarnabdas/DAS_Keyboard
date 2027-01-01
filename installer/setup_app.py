# SPDX-License-Identifier: AGPL-3.0-or-later
"""DAS Keyboard Windows installer with system-wide font setup."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import time
import winreg
from pathlib import Path

APP_NAME = "DAS Keyboard"
APP_VERSION = "1.6"
APP_PUBLISHER = "Arnab Das"
UNINSTALL_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\DASKeyboard"
MARKER = ".das_keyboard_install"
CREATE_NO_WINDOW = 0x08000000
KNOWN_INSTALL_ENTRIES = {
    "DAS Keyboard.exe",
    "Uninstall.exe",
    "_internal",
    "assets",
    "LICENSE",
    "README.md",
    MARKER,
}


def resource_path(relative: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / relative


def payload_root() -> Path:
    for candidate in (
        resource_path("payload"),
        resource_path("payload/DAS Keyboard"),
    ):
        if (candidate / "DAS Keyboard.exe").is_file():
            return candidate
    raise FileNotFoundError("Installer payload is missing.")


def default_install_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA")
    if not base:
        base = str(Path.home() / "AppData" / "Local")
    return Path(base) / "Programs" / APP_NAME


def stop_running_app(target: Path) -> None:
    """Stop DAS Keyboard instances running from the install folder being replaced."""

    script = r"""
$sep = [System.IO.Path]::DirectorySeparatorChar
$target = [System.IO.Path]::GetFullPath($env:DAS_TARGET_DIR).TrimEnd($sep) + $sep
Get-CimInstance Win32_Process | Where-Object {
    $_.ExecutablePath -and $_.ExecutablePath.StartsWith($target, [System.StringComparison]::OrdinalIgnoreCase)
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


def install_files(target: Path, progress=None) -> dict:
    source = payload_root()
    target = target.expanduser().resolve()
    if target.parent == target or len(target.parts) < 3:
        raise RuntimeError("Refusing to install into an unsafe location.")
    marker = target / MARKER
    if target.exists():
        if not target.is_dir():
            raise RuntimeError("The install location is not a folder.")
        entries = list(target.iterdir())
        recognized = (
            marker.is_file()
            or (target / "DAS Keyboard.exe").is_file()
            or (entries and all(entry.name in KNOWN_INSTALL_ENTRIES for entry in entries))
        )
        if entries and not recognized:
            raise RuntimeError(
                "The install folder is not empty and is not a DAS Keyboard installation."
            )
        stop_running_app(target)
        for attempt in range(20):
            try:
                shutil.rmtree(target)
                break
            except PermissionError:
                if attempt == 19:
                    raise RuntimeError(
                        "The install folder is in use. Close DAS Keyboard and try again."
                    ) from None
                time.sleep(0.25)
    target.mkdir(parents=True, exist_ok=True)

    files = [path for path in source.rglob("*") if path.is_file()]
    total = sum(path.stat().st_size for path in files) or 1
    copied = 0
    for index, path in enumerate(files, start=1):
        relative = path.relative_to(source)
        destination = target / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, destination)
        copied += path.stat().st_size
        if progress is not None:
            progress(min(92.0, 92.0 * copied / total), f"Installing {relative.name}... ({index}/{len(files)})")

    marker.write_text(APP_VERSION + "\n", encoding="utf-8")
    if progress is not None:
        progress(95.0, "Finishing installation...")
    total_size = sum(
        path.stat().st_size for path in target.rglob("*") if path.is_file()
    )
    return {"target": target, "size_bytes": total_size}


def create_shortcuts(target: Path, *, desktop: bool) -> None:
    exe = target / "DAS Keyboard.exe"
    script = r"""
$ws = New-Object -ComObject WScript.Shell
function New-DasLink([string]$folder, [string]$name) {
    if (-not $folder) { return }
    $path = Join-Path $folder $name
    $link = $ws.CreateShortcut($path)
    $link.TargetPath = $env:DAS_TARGET_EXE
    $link.WorkingDirectory = $env:DAS_TARGET_DIR
    $link.IconLocation = "$env:DAS_TARGET_EXE,0"
    $link.Description = "DAS Keyboard"
    $link.Save()
}
New-DasLink ([Environment]::GetFolderPath('Programs')) 'DAS Keyboard.lnk'
if ($env:DAS_CREATE_DESKTOP -eq '1') {
    New-DasLink ([Environment]::GetFolderPath('Desktop')) 'DAS Keyboard.lnk'
}
"""
    env = os.environ.copy()
    env["DAS_TARGET_EXE"] = str(exe)
    env["DAS_TARGET_DIR"] = str(target)
    env["DAS_CREATE_DESKTOP"] = "1" if desktop else "0"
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
        check=True,
        timeout=30,
    )


def register_uninstall(target: Path, size_bytes: int) -> None:
    exe = target / "DAS Keyboard.exe"
    uninstaller = target / "Uninstall.exe"
    values = {
        "DisplayName": APP_NAME,
        "DisplayVersion": APP_VERSION,
        "Publisher": APP_PUBLISHER,
        "DisplayIcon": f"{exe},0",
        "InstallLocation": str(target),
        "UninstallString": f'"{uninstaller}"',
        "QuietUninstallString": f'"{uninstaller}" --silent',
        "InstallDate": time.strftime("%Y%m%d"),
        "NoModify": 1,
        "NoRepair": 1,
        "EstimatedSize": max(1, size_bytes // 1024),
    }
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY) as key:
        for name, value in values.items():
            kind = winreg.REG_DWORD if isinstance(value, int) else winreg.REG_SZ
            winreg.SetValueEx(key, name, 0, kind, value)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--test-install", default="")
    parser.add_argument("--smoke-test", action="store_true")
    args, _unknown = parser.parse_known_args(argv)

    if args.test_install:
        try:
            install_files(Path(args.test_install))
            return 0
        except Exception:
            return 1

    from PySide6.QtCore import QTimer
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication

    from m3_ui import bundle_asset, center_window
    from setup_ui import SetupWindow

    app = QApplication.instance() or QApplication([APP_NAME, "Setup"])
    app.setStyle("Fusion")
    icon_path = bundle_asset("das_keyboard.ico")
    if icon_path.is_file():
        app.setWindowIcon(QIcon(str(icon_path)))
    window = SetupWindow()
    center_window(window)
    window.show()
    if args.smoke_test:
        QTimer.singleShot(420, window.request_close)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
