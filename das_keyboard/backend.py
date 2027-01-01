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
    ACTION_HOTKEYS,
    DEFAULT_HOTKEYS,
    MODES,
    VOICE_ALLOWED_KEYS,
)

APP_NAME = "DAS Keyboard"
APP_VERSION = "1.7"
APP_ID = "DASKeyboard"


@dataclass
class Settings:
    mode: str = "english"
    always_on_top: bool = True
    hotkey_classic: str = "1"
    hotkey_unicode: str = "2"
    hotkey_english: str = "3"
    hotkey_voice: str = "WIN"
    hotkey_converter: str = "4"
    hotkey_viewer: str = "5"
    hotkey_settings: str = "6"
    appearance: str = "dark"
    pill_x: int | None = None
    pill_y: int | None = None
    docx_choice: str = ""


def default_settings_path() -> Path:
    base = os.environ.get("LOCALAPPDATA")
    if not base:
        base = str(Path.home() / "AppData" / "Local")
    return Path(base) / APP_ID / "settings.json"


def _valid_digit(value) -> bool:
    return isinstance(value, str) and len(value) == 1 and value.isascii() and value.isdigit()


def _valid_voice_key(value) -> bool:
    if not isinstance(value, str):
        return False
    upper = value.upper()
    return upper == "WIN" or upper in VOICE_ALLOWED_KEYS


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

    for name in ACTION_HOTKEYS:
        value = data.get(f"hotkey_{name}")
        setattr(
            settings,
            f"hotkey_{name}",
            value if _valid_digit(value) else DEFAULT_HOTKEYS[name],
        )
    voice = data.get("hotkey_voice")
    settings.hotkey_voice = (
        voice.upper() if _valid_voice_key(voice) else DEFAULT_HOTKEYS["voice"]
    )

    for name in ("pill_x", "pill_y"):
        value = _parse_int(data.get(name))
        if value is not None:
            setattr(settings, name, value)
    if data.get("docx_choice") in ("odt", "docx"):
        settings.docx_choice = data["docx_choice"]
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
            "converter": self.settings.hotkey_converter,
            "viewer": self.settings.hotkey_viewer,
            "settings": self.settings.hotkey_settings,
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

    def drain_hook_events(self) -> tuple[str | None, bool, list[str]]:
        latest: str | None = None
        voice_toggle = False
        actions: list[str] = []
        while True:
            try:
                kind, value = self.hook.events.get_nowait()
            except queue.Empty:
                break
            if kind == "mode":
                latest = str(value)
            elif kind == "voice":
                voice_toggle = True
            elif kind == "action":
                actions.append(str(value))
        return latest, voice_toggle, actions

    def set_hotkeys(
        self,
        classic: str,
        unicode: str,
        english: str,
        voice: str,
        converter: str,
        viewer: str,
        settings_key: str,
    ) -> bool:
        actions = [classic, unicode, english, converter, viewer, settings_key]
        if any(not _valid_digit(key) for key in actions) or len(set(actions)) != len(actions):
            return False
        voice_key = voice.upper()
        if not _valid_voice_key(voice_key):
            return False
        self.hotkeys.update(
            {
                "classic": actions[0],
                "unicode": actions[1],
                "english": actions[2],
                "voice": voice_key,
                "converter": actions[3],
                "viewer": actions[4],
                "settings": actions[5],
            }
        )
        self.settings.hotkey_classic = actions[0]
        self.settings.hotkey_unicode = actions[1]
        self.settings.hotkey_english = actions[2]
        self.settings.hotkey_voice = voice_key
        self.settings.hotkey_converter = actions[3]
        self.settings.hotkey_viewer = actions[4]
        self.settings.hotkey_settings = actions[5]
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
