# SPDX-License-Identifier: AGPL-3.0-or-later
"""Paths to bundled application resources in source and frozen builds."""

from __future__ import annotations

import sys
from pathlib import Path


def resource_root() -> Path:
    """Return the folder that contains ``assets/``."""

    if getattr(sys, "frozen", False):
        bundle = getattr(sys, "_MEIPASS", None)
        if bundle:
            return Path(bundle)
        return Path(sys.executable).resolve().parent / "_internal"
    return Path(__file__).resolve().parent.parent


def asset_path(name: str) -> Path:
    """Resolve a path under ``assets/`` for source runs and PyInstaller builds."""

    return resource_root() / "assets" / name


def vendor_path(name: str) -> Path:
    """Resolve a path under ``vendor/`` for source runs and PyInstaller builds."""

    return resource_root() / "vendor" / name


def ansi2unicode_root() -> Path:
    """Return the folder containing the bundled ansi2unicode package in source."""

    if getattr(sys, "frozen", False):
        return resource_root()
    return resource_root() / "vendor" / "ansi2unicode"


def ansi2unicode_fonts_dir() -> Path:
    """Return the bundled Noto Serif Bengali W94 fonts folder."""

    if getattr(sys, "frozen", False):
        return resource_root() / "ansi2unicode" / "fonts"
    return ansi2unicode_root() / "ansi2unicode" / "fonts"
