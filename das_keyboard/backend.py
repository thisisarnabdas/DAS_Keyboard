# SPDX-License-Identifier: AGPL-3.0-or-later
"""DAS Keyboard backend: settings, hook state, hotkeys and startup logic.

This module has no Qt dependency. The UI layer talks to Backend and listens to
signals or polls events through the queue helpers exposed here.
"""

from __future__ import annotations

import json
import os
import queue
from dataclasses import asdict, dataclass
from pathlib import Path

from . import autostart
from .global_hook import GlobalDASKEYHook
from .layout import load_classic_layout, load_unicode_layout
from .modes import (
    DEFAULT_HOTKEYS,
    MODES,
)

APP_NAME = "DAS Keyboard"
APP_VERSION = "1.1"
APP_ID = "DASKeyboard"


@dataclass
class Settings:
    mode: str = "english"
    always_on_top: bool = True
    hotkey_classic: str = "B"
    hotkey_unicode: str = "V"
    hotkey_english: str = "E"
    hotkey_voice: str = "M"
    appearance: str = "dark"
    pill_x: int | None = None
    pill_y: int | None = None


def default_settings_path() -> Path:
    base = os.environ.get("LOCALAPPDATA")
    if not base:
        base = str(Path.home() / "AppData" / "Local")
    return Path(base) / APP_ID / "settings.json"


def _valid_letter(value) -> bool:
    return isinstance(value, str) and len(value) == 1 and value.isalpha() and value.isascii()


def _parse_int(value) -> int | None:
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    return None


def load_settings(path: str | os.PathLike[str]) -> Settings:
    """Load settings, accepting the previous app version's JSON shape."""

    settings = Settings()
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return settings
    if not isinstance(data, dict):
        return settings

    if data.get("mode") in MODES:
        settings.mode = data["mode"]
    elif data.get("start_in_bangla") is True:
        settings.mode = "classic" if data.get("layout") == "classic" else "unicode"

    if isinstance(data.get("always_on_top"), bool):
        settings.always_on_top = data["always_on_top"]

    appearance = data.get("appearance")
    if appearance in ("light", "dark"):
        settings.appearance = appearance
    elif data.get("theme") in ("light", "dark"):
        settings.appearance = data["theme"]

    for name, default in (
        ("hotkey_classic", DEFAULT_HOTKEYS["classic"]),
        ("hotkey_unicode", DEFAULT_HOTKEYS["unicode"]),
        ("hotkey_english", DEFAULT_HOTKEYS["english"]),
        ("hotkey_voice", DEFAULT_HOTKEYS["voice"]),
    ):
        value = data.get(name)
        setattr(settings, name, value.upper() if _valid_letter(value) else default)

    for name in ("pill_x", "pill_y"):
        value = _parse_int(data.get(name))
        if value is not None:
            setattr(settings, name, value)
    return settings


def save_settings(path: str | os.PathLike[str], settings: Settings) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(asdict(settings), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


class Backend:
    """Pure application logic used by the Qt UI controller."""

    def __init__(self, settings_path: str | os.PathLike[str] | None = None) -> None:
        self.settings_path = (
            Path(settings_path) if settings_path is not None else default_settings_path()
        )
        self.settings = load_settings(self.settings_path)
        self.layouts = {
            "unicode": load_unicode_layout(),
            "classic": load_classic_layout(),
        }
        self.hotkeys = {
            "classic": self.settings.hotkey_classic,
            "unicode": self.settings.hotkey_unicode,
            "english": self.settings.hotkey_english,
            "voice": self.settings.hotkey_voice,
        }
        self.hook = GlobalDASKEYHook(
            layouts=self.layouts,
            start_mode=self.settings.mode,
            hotkeys=self.hotkeys,
            announce=False,
        )
        self.startup_enabled = autostart.is_enabled()
        self._stopped = False

    @property
    def mode(self) -> str:
        return self.hook.mode

    def start_hook(self) -> None:
        self.hook.start()

    def stop_hook(self) -> None:
        if self._stopped:
            return
        self._stopped = True
        self.hook.stop()

    def set_mode(self, mode: str) -> bool:
        if mode not in MODES:
            return False
        self.hook.set_mode(mode)
        return True

    def drain_hook_events(self) -> tuple[str | None, bool]:
        latest: str | None = None
        voice_toggle = False
        while True:
            try:
                kind, value = self.hook.events.get_nowait()
            except queue.Empty:
                break
            if kind == "mode":
                latest = str(value)
            elif kind == "voice":
                voice_toggle = True
        return latest, voice_toggle

    def set_hotkeys(self, classic: str, unicode: str, english: str, voice: str) -> bool:
        letters = [classic.upper(), unicode.upper(), english.upper(), voice.upper()]
        if any(not _valid_letter(letter) for letter in letters) or len(set(letters)) != 4:
            return False
        self.hotkeys.update(
            {
                "classic": letters[0],
                "unicode": letters[1],
                "english": letters[2],
                "voice": letters[3],
            }
        )
        self.settings.hotkey_classic = letters[0]
        self.settings.hotkey_unicode = letters[1]
        self.settings.hotkey_english = letters[2]
        self.settings.hotkey_voice = letters[3]
        self.hook.set_hotkeys(self.hotkeys)
        return True

    def set_autostart(self, enabled: bool) -> str | None:
        try:
            autostart.set_enabled(bool(enabled))
            self.startup_enabled = autostart.is_enabled()
            return None
        except OSError as exc:
            self.startup_enabled = autostart.is_enabled()
            return str(exc)

    def save(self) -> None:
        save_settings(self.settings_path, self.settings)
