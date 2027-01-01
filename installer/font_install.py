# SPDX-License-Identifier: AGPL-3.0-or-later
"""System-wide and per-user installation helpers for bundled fonts."""

from __future__ import annotations

import ctypes
import hashlib
import os
import shutil
import winreg
from pathlib import Path

FONT_REGISTRY_KEY = r"Software\Microsoft\Windows NT\CurrentVersion\Fonts"
FONT_LINK_KEY = r"Software\Microsoft\Windows NT\CurrentVersion\FontLink\SystemLink"
FONT_LINK_ENTRY = "NotoSerifBengaliW94-Regular.ttf,Noto Serif Bengali W94"
FONT_LINK_BASES = (
    "Segoe UI",
    "Segoe UI Semibold",
    "Segoe UI Light",
    "Segoe UI Semilight",
    "Calibri",
    "Calibri Light",
    "Aptos",
    "Aptos Display",
    "Arial",
    "Times New Roman",
    "Cambria",
    "Georgia",
    "Tahoma",
    "Verdana",
    "Courier New",
    "Consolas",
)
WM_FONTCHANGE = 0x001D
HWND_BROADCAST = 0xFFFF
SMTO_ABORTIFHUNG = 0x0002

FONT_FILES = {
    "Sthiti (TrueType)": "Sthiti.ttf",
    "Sthiti Bold (TrueType)": "Sthiti Bold.ttf",
    "Sthiti Italic (TrueType)": "Sthiti Italic.ttf",
    "Sthiti Bold Italic (TrueType)": "Sthiti Bold Italic.ttf",
}

UNICODE_FONT_FILES = {
    "Noto Serif Bengali W94 (TrueType)": "NotoSerifBengaliW94-Regular.ttf",
    "Noto Serif Bengali W94 Bold (TrueType)": "NotoSerifBengaliW94-Bold.ttf",
    "Noto Serif Bengali W94 Digits (TrueType)": "NotoSerifBengaliW94Digits-Regular.ttf",
    "Noto Serif Bengali W94 Digits Bold (TrueType)": "NotoSerifBengaliW94Digits-Bold.ttf",
}

FONT_GROUPS = (FONT_FILES, UNICODE_FONT_FILES)


def default_fonts_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA")
    if not base:
        base = str(Path.home() / "AppData" / "Local")
    return Path(base) / "Microsoft" / "Windows" / "Fonts"


def system_fonts_dir() -> Path:
    base = os.environ.get("WINDIR")
    if not base:
        base = r"C:\Windows"
    return Path(base) / "Fonts"


def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def configure_font_links(
    *,
    hive=winreg.HKEY_LOCAL_MACHINE,
    key_path: str = FONT_LINK_KEY,
    add: bool = True,
) -> None:
    """Link common office fonts to W94 so Bengali text falls back to it."""

    try:
        key = winreg.CreateKey(hive, key_path)
    except OSError:
        if add:
            raise
        return
    with key:
        for base in FONT_LINK_BASES:
            try:
                existing, _kind = winreg.QueryValueEx(key, base)
            except OSError:
                existing = []
            if isinstance(existing, str):
                values = [existing]
            else:
                values = [str(item) for item in (existing or [])]
            cleaned = [item for item in values if item != FONT_LINK_ENTRY]
            if add:
                updated = [FONT_LINK_ENTRY, *cleaned]
                winreg.SetValueEx(key, base, 0, winreg.REG_MULTI_SZ, updated)
            elif cleaned:
                winreg.SetValueEx(key, base, 0, winreg.REG_MULTI_SZ, cleaned)
            else:
                try:
                    winreg.DeleteValue(key, base)
                except OSError:
                    pass


def locate_fonts_dir(app_dir: Path) -> Path:
    """Find the bundled Sthiti font folder in a source or PyInstaller layout."""

    app_dir = Path(app_dir)
    for candidate in (
        app_dir / "assets" / "fonts",
        app_dir / "_internal" / "assets" / "fonts",
    ):
        if all((candidate / filename).is_file() for filename in FONT_FILES.values()):
            return candidate
    raise FileNotFoundError("Bundled Sthiti fonts are missing from the installation.")


def locate_unicode_fonts_dir(app_dir: Path) -> Path:
    """Find the bundled Noto Serif Bengali W94 font folder."""

    app_dir = Path(app_dir)
    for candidate in (
        app_dir / "ansi2unicode" / "fonts",
        app_dir / "_internal" / "ansi2unicode" / "fonts",
    ):
        if all(
            (candidate / filename).is_file()
            for filename in UNICODE_FONT_FILES.values()
        ):
            return candidate
    raise FileNotFoundError(
        "Bundled Noto Serif Bengali W94 fonts are missing from the installation."
    )


def _notify_font_change() -> None:
    try:
        result = ctypes.c_size_t()
        ctypes.windll.user32.SendMessageTimeoutW(
            HWND_BROADCAST,
            WM_FONTCHANGE,
            0,
            0,
            SMTO_ABORTIFHUNG,
            1000,
            ctypes.byref(result),
        )
    except Exception:
        pass


def _same_file_contents(source: Path, destination: Path) -> bool:
    try:
        if source.stat().st_size != destination.stat().st_size:
            return False
        with source.open("rb") as left, destination.open("rb") as right:
            while True:
                left_chunk = left.read(65536)
                right_chunk = right.read(65536)
                if left_chunk != right_chunk:
                    return False
                if not left_chunk:
                    return True
    except OSError:
        return False


def _alternate_font_name(source: Path, filename: str) -> str:
    digest = hashlib.sha256(source.read_bytes()).hexdigest()[:8]
    path = Path(filename)
    return f"{path.stem}-{digest}{path.suffix}"


def _is_alternate_font_name(name: str, filename: str) -> bool:
    suffix = Path(filename).suffix.casefold()
    stem = Path(filename).stem.casefold()
    lowered = name.casefold()
    if not (lowered.startswith(stem + "-") and lowered.endswith(suffix)):
        return False
    middle = lowered[len(stem) + 1 : len(lowered) - len(suffix)]
    return len(middle) == 8 and all(char in "0123456789abcdef" for char in middle)


def _copy_font_file(source: Path, fonts_dir: Path, filename: str) -> tuple[Path, bool]:
    """Copy a font without failing when an identical installed file is locked."""

    destination = fonts_dir / filename
    if destination.is_file() and _same_file_contents(source, destination):
        return destination, False
    temp = fonts_dir / f".{filename}.{os.getpid()}.tmp"
    try:
        shutil.copy2(source, temp)
        try:
            os.replace(temp, destination)
            return destination, True
        except PermissionError:
            pass
    finally:
        try:
            temp.unlink()
        except OSError:
            pass

    alternate = fonts_dir / _alternate_font_name(source, filename)
    if alternate.is_file() and _same_file_contents(source, alternate):
        return alternate, False
    try:
        shutil.copy2(source, alternate)
    except OSError as exc:
        raise RuntimeError(f"Could not install font {filename}: {exc}") from exc
    return alternate, True


def _install_font_group(
    source_dir: Path,
    fonts_dir: Path,
    register_key: str,
    font_files: dict[str, str],
    *,
    hive=winreg.HKEY_CURRENT_USER,
) -> list[Path]:
    installed: list[Path] = []
    with winreg.CreateKey(hive, register_key) as key:
        for display_name, filename in font_files.items():
            source = source_dir / filename
            destination, copied = _copy_font_file(source, fonts_dir, filename)
            try:
                registered_value = winreg.QueryValueEx(key, display_name)[0]
            except OSError:
                registered_value = None
            if copied or registered_value != str(destination):
                try:
                    ctypes.windll.gdi32.AddFontResourceW(str(destination))
                except Exception:
                    pass
            winreg.SetValueEx(key, display_name, 0, winreg.REG_SZ, str(destination))
            installed.append(destination)
    return installed


def install_fonts(
    source_dir: Path,
    fonts_dir: Path | None = None,
    register_key: str = FONT_REGISTRY_KEY,
    *,
    unicode_source_dir: Path | None = None,
    systemwide: bool = False,
    hive=None,
    font_link_key: str = FONT_LINK_KEY,
) -> list[Path]:
    """Copy bundled fonts into the system or per-user font folder and register them."""

    source_dir = Path(source_dir)
    if fonts_dir is not None:
        fonts_dir = Path(fonts_dir)
    else:
        fonts_dir = system_fonts_dir() if systemwide else default_fonts_dir()
    root_hive = (
        hive
        if hive is not None
        else (winreg.HKEY_LOCAL_MACHINE if systemwide else winreg.HKEY_CURRENT_USER)
    )
    unicode_dir = Path(unicode_source_dir) if unicode_source_dir is not None else None
    missing = [
        filename for filename in FONT_FILES.values() if not (source_dir / filename).is_file()
    ]
    if unicode_dir is not None:
        missing.extend(
            filename
            for filename in UNICODE_FONT_FILES.values()
            if not (unicode_dir / filename).is_file()
        )
    if missing:
        raise FileNotFoundError("Missing bundled fonts: " + ", ".join(missing))

    fonts_dir.mkdir(parents=True, exist_ok=True)
    installed = _install_font_group(
        source_dir, fonts_dir, register_key, FONT_FILES, hive=root_hive
    )
    if unicode_dir is not None:
        installed.extend(
            _install_font_group(
                unicode_dir, fonts_dir, register_key, UNICODE_FONT_FILES, hive=root_hive
            )
        )
    if systemwide and unicode_dir is not None:
        configure_font_links(hive=root_hive, key_path=font_link_key, add=True)
    _notify_font_change()
    return installed


def remove_fonts(
    fonts_dir: Path | None = None,
    register_key: str = FONT_REGISTRY_KEY,
    *,
    systemwide: bool = False,
    hive=None,
    font_link_key: str = FONT_LINK_KEY,
) -> None:
    """Remove bundled font files and their system or per-user registrations."""

    if fonts_dir is not None:
        fonts_dir = Path(fonts_dir)
    else:
        fonts_dir = system_fonts_dir() if systemwide else default_fonts_dir()
    root_hive = (
        hive
        if hive is not None
        else (winreg.HKEY_LOCAL_MACHINE if systemwide else winreg.HKEY_CURRENT_USER)
    )
    if systemwide:
        configure_font_links(hive=root_hive, key_path=font_link_key, add=False)
    removed: list[Path] = []
    try:
        key = winreg.OpenKey(
            root_hive,
            register_key,
            0,
            winreg.KEY_READ | winreg.KEY_SET_VALUE,
        )
    except OSError:
        key = None
    if key is not None:
        with key:
            for font_files in FONT_GROUPS:
                for display_name, filename in font_files.items():
                    try:
                        value, _kind = winreg.QueryValueEx(key, display_name)
                    except OSError:
                        continue
                    if not isinstance(value, str):
                        continue
                    path = Path(value)
                    if path.name.casefold() != filename.casefold() and not _is_alternate_font_name(
                        path.name, filename
                    ):
                        continue
                    try:
                        winreg.DeleteValue(key, display_name)
                    except OSError:
                        pass
                    if path not in removed:
                        removed.append(path)

    for font_files in FONT_GROUPS:
        for filename in font_files.values():
            candidates = [fonts_dir / filename]
            if fonts_dir.is_dir():
                try:
                    candidates.extend(
                        entry
                        for entry in fonts_dir.iterdir()
                        if entry.is_file() and _is_alternate_font_name(entry.name, filename)
                    )
                except OSError:
                    pass
            for candidate in candidates:
                if candidate not in removed and candidate.is_file():
                    removed.append(candidate)

    for path in removed:
        try:
            ctypes.windll.gdi32.RemoveFontResourceW(str(path))
        except Exception:
            pass
        try:
            path.unlink()
        except OSError:
            pass
    if removed:
        _notify_font_change()
