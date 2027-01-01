"""System-wide DAS Keyboard hook for Windows.

This module is the backend for main.py (DAS Keyboard). It can also be run
alone for diagnostics with:  .venv\\Scripts\\python.exe global_hook.py
Modes are classic, unicode and english. Default hotkeys are
Right Ctrl+1 (Classic), Right Ctrl+2 (Unicode), Right Ctrl+3 (English),
Right Ctrl+4 (Converter), Right Ctrl+5 (Layout Viewer), Right Ctrl+6
(Settings) and Ctrl+Win (voice typing); the UI can change them at runtime.
The hook starts in English pass-through mode by default.

How it works:
- SetWindowsHookExW(WH_KEYBOARD_LL) watches physical key presses.
- The callback only updates the typing engine and drops tiny actions into a
  queue; a worker thread batches each key's actions into one SendInput call
  and sends the Unicode/Backspace/Left/Right input. The callback never
  injects input itself.

Important limits:
- UIPI (User Interface Privilege Isolation): Windows blocks a normal process
  from sending input to elevated ("Run as administrator") windows such as
  Task Manager, an elevated terminal, or UAC prompts. Run this script from an
  elevated terminal only if you need that and understand the risk.
- Antivirus / EDR false positives: a global keyboard hook plus SendInput can
  look like a keylogger or automation tool. Windows Defender, SmartScreen, or
  corporate security software may warn about or block this script and any
  packaged .exe built from it. Only whitelist a build you made yourself.

This is a personal learning project, not a product. It does not include,
copy, or validate any third-party license or program code.
"""

from __future__ import annotations

import argparse
import ctypes
import queue
import sys
import threading
import time
from ctypes import wintypes
from functools import lru_cache

from .engine import Action, TypingEngine
from .layout import load_classic_layout, load_unicode_layout
from .modes import ACTION_HOTKEYS, DEFAULT_HOTKEYS, MODES, VOICE_ALLOWED_KEYS

# ---------------------------------------------------------------------------
# Win32 constants
# ---------------------------------------------------------------------------
WH_KEYBOARD_LL = 13
HC_ACTION = 0

WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
WM_SYSKEYDOWN = 0x0104
WM_SYSKEYUP = 0x0105
WM_QUIT = 0x0012

PM_NOREMOVE = 0x0000

LLKHF_INJECTED = 0x00000010
LLKHF_ALTDOWN = 0x00000020

INPUT_KEYBOARD = 1
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004

VK_BACK = 0x08
VK_RETURN = 0x0D
VK_SHIFT = 0x10
VK_CONTROL = 0x11
VK_MENU = 0x12
VK_LEFT = 0x25
VK_RIGHT = 0x27
VK_LWIN = 0x5B
VK_RWIN = 0x5C
VK_RCONTROL = 0xA3

# Stamped on every event our worker injects. This lets the optional test mode
# tell our own injected output apart from simulated physical test input.
INJECT_MARKER = 0x42494A59

# ---------------------------------------------------------------------------
# Win32 structures and function prototypes
# ---------------------------------------------------------------------------
LRESULT = ctypes.c_ssize_t
ULONG_PTR = ctypes.c_size_t
HHOOK = ctypes.c_void_p
HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("vkCode", wintypes.DWORD),
        ("scanCode", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]


class POINT(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


class MSG(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("message", wintypes.UINT),
        ("wParam", wintypes.WPARAM),
        ("lParam", wintypes.LPARAM),
        ("time", wintypes.DWORD),
        ("pt", POINT),
    ]


user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

user32.SetWindowsHookExW.argtypes = [
    ctypes.c_int,
    HOOKPROC,
    wintypes.HINSTANCE,
    wintypes.DWORD,
]
user32.SetWindowsHookExW.restype = HHOOK
user32.UnhookWindowsHookEx.argtypes = [HHOOK]
user32.UnhookWindowsHookEx.restype = wintypes.BOOL
user32.CallNextHookEx.argtypes = [HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
user32.CallNextHookEx.restype = LRESULT
user32.GetMessageW.argtypes = [ctypes.POINTER(MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
user32.GetMessageW.restype = ctypes.c_int
user32.PeekMessageW.argtypes = [
    ctypes.POINTER(MSG),
    wintypes.HWND,
    wintypes.UINT,
    wintypes.UINT,
    wintypes.UINT,
]
user32.PeekMessageW.restype = wintypes.BOOL
user32.TranslateMessage.argtypes = [ctypes.POINTER(MSG)]
user32.TranslateMessage.restype = wintypes.BOOL
user32.DispatchMessageW.argtypes = [ctypes.POINTER(MSG)]
user32.DispatchMessageW.restype = LRESULT
user32.PostThreadMessageW.argtypes = [
    wintypes.DWORD,
    wintypes.UINT,
    wintypes.WPARAM,
    wintypes.LPARAM,
]
user32.PostThreadMessageW.restype = wintypes.BOOL
user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
user32.SendInput.restype = wintypes.UINT
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short

kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
kernel32.GetModuleHandleW.restype = wintypes.HMODULE
kernel32.GetCurrentThreadId.argtypes = []
kernel32.GetCurrentThreadId.restype = wintypes.DWORD


def _key_event(vk: int = 0, scan: int = 0, flags: int = 0) -> INPUT:
    item = INPUT()
    item.type = INPUT_KEYBOARD
    item.ki = KEYBDINPUT(vk, scan, flags, 0, INJECT_MARKER)
    return item


@lru_cache(maxsize=64)
def _key_pair(vk: int = 0, scan: int = 0, down_flags: int = 0, up_flags: int = 0) -> tuple[INPUT, ...]:
    return (
        _key_event(vk, scan, down_flags),
        _key_event(vk, scan, up_flags | KEYEVENTF_KEYUP),
    )


@lru_cache(maxsize=1024)
def _unicode_pair(unit: int) -> tuple[INPUT, ...]:
    return (
        _key_event(scan=unit, flags=KEYEVENTF_UNICODE),
        _key_event(
            scan=unit,
            flags=KEYEVENTF_UNICODE | KEYEVENTF_KEYUP,
        ),
    )


def _send_inputs(events: list[INPUT]) -> int:
    """Send events in one SendInput call and return how many were accepted."""

    if not events:
        return 0
    array = (INPUT * len(events))(*events)
    return int(user32.SendInput(len(events), array, ctypes.sizeof(INPUT)))


class GlobalDASKEYHook:
    """Install the low-level keyboard hook and translate keys system-wide."""

    def __init__(
        self,
        *,
        layout=None,
        classic_layout=None,
        layouts: dict | None = None,
        start_mode: str = "english",
        hotkeys: dict | None = None,
        accept_injected: bool = False,
        announce: bool = True,
    ) -> None:
        if layouts is not None:
            self.layouts = {
                "unicode": layouts["unicode"],
                "classic": layouts["classic"],
            }
        else:
            self.layouts = {
                "unicode": layout if layout is not None else load_unicode_layout(),
                "classic": (
                    classic_layout if classic_layout is not None else load_classic_layout()
                ),
            }
        self._accept_injected = accept_injected
        self._announce = announce
        self.layout = self.layouts["unicode"]
        self.engine = None
        self.mode = "english"
        self._hotkeys = dict(DEFAULT_HOTKEYS)
        self._hotkey_map: dict[int, str] = {}
        self._voice_hotkey = DEFAULT_HOTKEYS["voice"]
        self.set_hotkeys(hotkeys or {}, post=False)

        # UI-facing thread-safe notifications: ("mode", mode_name) tuples.
        self.events: queue.Queue = queue.Queue()

        self._hook_proc = HOOKPROC(self._keyboard_proc)
        self._hook_thread: threading.Thread | None = None
        self._worker_thread: threading.Thread | None = None
        self._hook_thread_id: int | None = None
        self._hook_handle: HHOOK | None = None
        self._out_queue: queue.Queue | None = None
        self._ready = threading.Event()
        self._start_error: BaseException | None = None
        self._inject_warned = False

        # Kept only by the hook thread.
        self._swallowed_vks: set[int] = set()
        self._captured_vks: set[int] = set()

        self._apply_mode(start_mode if start_mode in MODES else "english")

    # ------------------------------------------------------------------
    # State changes (safe to call from the UI thread or the hook callback)
    # ------------------------------------------------------------------
    @property
    def bangla_on(self) -> bool:
        """Compatibility helper: True for any active Bengali mode."""

        return self.mode != "english"

    def set_hotkeys(self, hotkeys: dict, *, post: bool = False) -> None:
        merged = dict(DEFAULT_HOTKEYS)
        for target in ACTION_HOTKEYS:
            value = hotkeys.get(target) if hotkeys else None
            if (
                isinstance(value, str)
                and len(value) == 1
                and value.isascii()
                and value.isdigit()
            ):
                merged[target] = value
        voice = hotkeys.get("voice") if hotkeys else None
        if isinstance(voice, str):
            upper = voice.upper()
            if upper == "WIN" or upper in VOICE_ALLOWED_KEYS:
                merged["voice"] = upper
        self._hotkeys = merged
        mapping: dict[int, str] = {}
        for target in ACTION_HOTKEYS:
            key = merged.get(target)
            if key:
                mapping[ord(key)] = target
        self._hotkey_map = mapping
        self._voice_hotkey = merged["voice"]

    def _apply_mode(self, mode: str) -> None:
        self.mode = mode
        if mode == "english":
            self.engine = None
            return
        if mode == "classic":
            self.layout = self.layouts["classic"]
            self.engine = TypingEngine(self.layout)
        elif mode == "unicode":
            self.layout = self.layouts["unicode"]
            self.engine = TypingEngine(self.layout)

    def set_mode(self, mode: str) -> None:
        if mode not in MODES:
            raise ValueError(f"Unknown mode: {mode}")
        if mode == self.mode:
            return
        self._apply_mode(mode)
        self.events.put(("mode", mode))

    def type_text(self, text: str) -> None:
        """Queue Unicode text to type into the currently focused window."""

        if not text:
            return
        action = Action("text", text=text)
        out = self._out_queue
        if out is not None:
            out.put(("actions", (action,)))
        else:
            self._inject_actions((action,))

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------
    @property
    def is_running(self) -> bool:
        return bool(
            self._hook_thread is not None
            and self._hook_thread.is_alive()
            and self._hook_handle
            and self._start_error is None
        )

    def start(self) -> None:
        if self.is_running:
            return
        self._ready.clear()
        self._start_error = None
        self._swallowed_vks = set()
        self._captured_vks = set()
        self._out_queue = queue.Queue()
        self._worker_thread = threading.Thread(
            target=self._worker_loop, name="DASKeyboardInjector", daemon=True
        )
        self._worker_thread.start()
        self._hook_thread = threading.Thread(
            target=self._hook_thread_main, name="DASKeyboardHook", daemon=True
        )
        self._hook_thread.start()
        if not self._ready.wait(timeout=5.0):
            self.stop()
            raise RuntimeError("Timed out while installing the keyboard hook")
        if self._start_error is not None:
            error = self._start_error
            self.stop()
            raise RuntimeError(f"Could not install keyboard hook: {error}") from error

    def stop(self) -> None:
        if self._hook_thread is not None and self._hook_thread.is_alive():
            if self._hook_thread_id:
                user32.PostThreadMessageW(self._hook_thread_id, WM_QUIT, 0, 0)
            self._hook_thread.join(timeout=3.0)
        if self._worker_thread is not None and self._worker_thread.is_alive():
            if self._out_queue is not None:
                self._out_queue.put(None)
            self._worker_thread.join(timeout=2.0)
        self._hook_thread = None
        self._worker_thread = None
        self._hook_thread_id = None
        self._hook_handle = None
        self._out_queue = None

    # ------------------------------------------------------------------
    # Hook thread
    # ------------------------------------------------------------------
    def _hook_thread_main(self) -> None:
        try:
            self._hook_thread_id = int(kernel32.GetCurrentThreadId())
            module = kernel32.GetModuleHandleW(None)
            self._hook_handle = user32.SetWindowsHookExW(
                WH_KEYBOARD_LL, self._hook_proc, module, 0
            )
            if not self._hook_handle:
                self._start_error = ctypes.WinError(ctypes.get_last_error())
                self._ready.set()
                return

            # Create this thread's message queue before reporting ready, so a
            # later PostThreadMessageW(WM_QUIT) cannot race the first GetMessage.
            msg = MSG()
            user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, PM_NOREMOVE)
            self._ready.set()

            while True:
                result = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if result == 0 or result == -1:
                    break
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
        except BaseException as exc:  # keep startup errors visible to the caller
            self._start_error = exc
            if not self._ready.is_set():
                self._ready.set()
        finally:
            if self._hook_handle:
                user32.UnhookWindowsHookEx(self._hook_handle)
                self._hook_handle = None

    # ------------------------------------------------------------------
    # Hook callback: parse, decide, return quickly. No SendInput here.
    # ------------------------------------------------------------------
    def _keyboard_proc(self, n_code: int, w_param: int, l_param: int) -> int:
        try:
            if n_code == HC_ACTION:
                kbd = ctypes.cast(l_param, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                if self._handle_key_event(kbd, w_param):
                    return 1
        except Exception:
            # A hook callback must never raise into Win32. Pass the key along.
            pass
        return int(user32.CallNextHookEx(self._hook_handle, n_code, w_param, l_param))

    def _handle_key_event(self, kbd: KBDLLHOOKSTRUCT, w_param: int) -> bool:
        """Return True when this physical key event should be swallowed."""

        vk = int(kbd.vkCode)

        # Our own injected output must never be translated again.
        if kbd.flags & LLKHF_INJECTED:
            if not self._accept_injected or kbd.dwExtraInfo == INJECT_MARKER:
                return False

        is_down = w_param in (WM_KEYDOWN, WM_SYSKEYDOWN)
        is_up = w_param in (WM_KEYUP, WM_SYSKEYUP)
        if not (is_down or is_up):
            return False

        if is_up:
            if vk in self._swallowed_vks:
                self._swallowed_vks.discard(vk)
                self._captured_vks.discard(vk)
                return True
            return False

        if vk in self._captured_vks:
            return True  # auto-repeat of a captured hotkey key

        ctrl, alt, shift, win, rctrl = self._modifier_state(kbd)

        # Right Ctrl + digit switches modes and opens tools.
        if rctrl and not alt and not shift and not win and vk in self._hotkey_map:
            target = self._hotkey_map[vk]
            self._swallowed_vks.add(vk)
            self._captured_vks.add(vk)
            if target in MODES:
                self.set_mode(target)
                if self._announce and self._out_queue is not None:
                    self._out_queue.put(("status", target))
            else:
                self.events.put(("action", target))
            return True

        # Voice typing: Ctrl+Win, or a customizable Ctrl+<allowed letter>.
        voice = self._voice_hotkey
        if voice == "WIN":
            if vk in (VK_LWIN, VK_RWIN) and ctrl and not alt and not shift:
                self._swallowed_vks.add(vk)
                self._captured_vks.add(vk)
                self.events.put(("voice", "toggle"))
                return True
        elif (
            vk == ord(voice)
            and ctrl
            and not alt
            and not shift
            and not win
        ):
            self._swallowed_vks.add(vk)
            self._captured_vks.add(vk)
            self.events.put(("voice", "toggle"))
            return True

        engine = self.engine
        if engine is None:
            return False
        if ctrl or alt or win:
            return False  # leave other Ctrl/Alt/Win shortcuts alone

        result = engine.feed(vk, shift=shift)
        if result.consume:
            self._swallowed_vks.add(vk)
            if result.actions and self._out_queue is not None:
                self._out_queue.put(("actions", result.actions))
            return True

        # Backspace/Enter on the layout engines and unmapped keys pass through.
        return False

    @staticmethod
    def _modifier_state(kbd: KBDLLHOOKSTRUCT) -> tuple[bool, bool, bool, bool, bool]:
        """Read the physical modifier state at the time of the event."""

        ctrl = bool(user32.GetAsyncKeyState(VK_CONTROL) & 0x8000)
        alt = bool(user32.GetAsyncKeyState(VK_MENU) & 0x8000) or bool(
            kbd.flags & LLKHF_ALTDOWN
        )
        shift = bool(user32.GetAsyncKeyState(VK_SHIFT) & 0x8000)
        win = bool(user32.GetAsyncKeyState(VK_LWIN) & 0x8000) or bool(
            user32.GetAsyncKeyState(VK_RWIN) & 0x8000
        )
        rctrl = bool(user32.GetAsyncKeyState(VK_RCONTROL) & 0x8000)
        return ctrl, alt, shift, win, rctrl

    # ------------------------------------------------------------------
    # Worker thread: performs SendInput away from the hook callback
    # ------------------------------------------------------------------
    def _worker_loop(self) -> None:
        assert self._out_queue is not None
        while True:
            item = self._out_queue.get()
            if item is None:
                return
            kind, payload = item
            if kind == "status":
                if self._announce:
                    print(f"[DAS Keyboard] Mode: {payload}", flush=True)
            elif kind == "actions":
                self._inject_actions(payload)

    @staticmethod
    def _append_action_events(events: list[INPUT], action: Action) -> None:
        """Append INPUT events for one action to a shared batch."""

        if action.kind == "text":
            raw = action.text.encode("utf-16-le")
            extend = events.extend
            for index in range(0, len(raw), 2):
                unit = raw[index] | (raw[index + 1] << 8)
                extend(_unicode_pair(unit))
        elif action.kind == "backspace":
            for _ in range(action.count):
                events.extend(_key_pair(vk=VK_BACK))
        elif action.kind == "left":
            for _ in range(action.count):
                events.extend(
                    _key_pair(
                        vk=VK_LEFT,
                        down_flags=KEYEVENTF_EXTENDEDKEY,
                    )
                )
        elif action.kind == "right":
            for _ in range(action.count):
                events.extend(
                    _key_pair(
                        vk=VK_RIGHT,
                        down_flags=KEYEVENTF_EXTENDEDKEY,
                    )
                )
        elif action.kind == "enter":
            for _ in range(action.count):
                events.extend(_key_pair(vk=VK_RETURN))

    def _inject_actions(self, actions) -> None:
        """Batch all actions from one key into a single SendInput call."""

        # MoveL (reph) uses Left/Right arrows while the user still holds Shift
        # for the physical shortcut. Injecting Left while Shift is down would
        # turn it into Shift+Left selection in the target app, so wait briefly
        # for the physical Shift release first.
        if any(action.kind in ("left", "right") for action in actions):
            deadline = time.monotonic() + 0.40
            while (user32.GetAsyncKeyState(VK_SHIFT) & 0x8000) and time.monotonic() < deadline:
                time.sleep(0.002)

        events: list[INPUT] = []
        for action in actions:
            self._append_action_events(events, action)
        if not events:
            return
        sent = _send_inputs(events)
        if sent != len(events) and not self._inject_warned:
            self._inject_warned = True
            print(
                f"[DAS Keyboard] SendInput accepted {sent}/{len(events)} events. "
                "The target window may be elevated (UIPI) or injection is blocked.",
                flush=True,
            )


def main() -> int:
    parser = argparse.ArgumentParser(description="DAS Keyboard hook diagnostics.")
    parser.add_argument(
        "--mode",
        choices=MODES,
        default="english",
        help="Starting mode (default: english).",
    )
    args = parser.parse_args()

    hook = GlobalDASKEYHook(start_mode=args.mode)
    try:
        hook.start()
    except Exception as exc:
        print(f"Could not start keyboard hook: {exc}", file=sys.stderr, flush=True)
        return 1

    print(
        f"DAS Keyboard hook is running. Mode: {hook.mode}. "
        "Right Ctrl+1 = Classic, Right Ctrl+2 = Unicode, Right Ctrl+3 = English, "
        "Right Ctrl+4 = Converter, Right Ctrl+5 = Layout Viewer, "
        "Right Ctrl+6 = Settings, Ctrl+Win = Voice. "
        "Press Ctrl+C in this window to quit.",
        flush=True,
    )
    try:
        while hook.is_running:
            time.sleep(0.25)
    except KeyboardInterrupt:
        print("\nStopping...", flush=True)
    finally:
        hook.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
