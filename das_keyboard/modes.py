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
    "classic": "1",
    "unicode": "2",
    "english": "3",
    "voice": "WIN",
    "converter": "4",
    "viewer": "5",
    "settings": "6",
}

# Common Ctrl shortcuts that must not be taken over by a custom voice key.
VOICE_RESERVED_KEYS = frozenset("ABCDFHILNOPRSTUVWXYZ")
VOICE_ALLOWED_KEYS = tuple(
    letter
    for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    if letter not in VOICE_RESERVED_KEYS
)
ACTION_HOTKEYS = ("classic", "unicode", "english", "converter", "viewer", "settings")


def hotkey_text(key: str) -> str:
    """Format a single-key hotkey as Right Ctrl + key."""

    return f"Right Ctrl + {str(key).upper()}"
