# SPDX-License-Identifier: AGPL-3.0-or-later
"""Mode names and display labels shared by DAS Keyboard modules."""

from __future__ import annotations

MODES = ("classic", "unicode", "english")

MODE_LABELS = {
    "classic": "বা • Classic",
    "unicode": "ইউ • Unicode",
    "english": "EN",
}

MODE_MENU_LABELS = {
    "classic": "Classic / ক্লাসিক",
    "unicode": "Unicode / ইউনিকোড",
    "english": "English / ইংরেজি",
}

MODE_MENU_ORDER = ("classic", "unicode", "english")

MODE_TOOLTIPS = {
    "classic": "Classic layout (ANSI)",
    "unicode": "Unicode Bengali",
    "english": "English pass-through",
}

DEFAULT_HOTKEYS = {
    "classic": "B",
    "unicode": "V",
    "english": "E",
    "voice": "M",
}


def hotkey_text(letter: str) -> str:
    """Format a single-letter hotkey as Ctrl + Alt + X."""

    return f"Ctrl + Alt + {letter.upper()}"
