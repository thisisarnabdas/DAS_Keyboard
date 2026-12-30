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
