# SPDX-License-Identifier: AGPL-3.0-or-later
"""Pure-Python typing engine for DAS Keyboard layouts.

The engine receives Windows virtual-key presses and returns small output
actions: insert text, press Backspace, or move the caret left/right.

It also keeps a model of the text and caret. The global hook turns the
actions into SendInput events, while tests and a simple typing box can read
engine.text and engine.cursor directly.
"""

from __future__ import annotations

from dataclasses import dataclass

from .layout import Layout

VK_BACK = 8
VK_RETURN = 13
VK_SPACE = 32

SENTINEL = "♠"
QUEUE_SIZE = 20
ZWNJ = "\u200c"  # zero-width non-joiner used by some Juk rules


@dataclass(frozen=True)
class Action:
    """One low-level output action.

    kind is "text", "backspace", "left", "right", or "enter".
    For "text", text holds the characters to insert.
    For the other kinds, count is the number of times to perform the key.
    """

    kind: str
    text: str = ""
    count: int = 1


@dataclass(frozen=True)
class FeedResult:
    """What the caller should do after feeding one key.

    consume=True means the key was translated by the Bangla engine and the
    caller should swallow the physical key. consume=False means the key is
    handled by the normal application (for example Backspace and Enter).
    The actions are always suitable for a local typing widget; the global
    hook only injects actions when consume is True.
    """

    consume: bool
    actions: tuple[Action, ...]


class TypingEngine:
    """Stateful DAS Keyboard typing engine for one layout."""

    def __init__(self, layout: Layout, initial_text: str = "") -> None:
        self.layout = layout
        self.reset(initial_text)

    def reset(self, text: str = "") -> None:
        """Clear all typing state and start with text already on screen."""

        self.text = text
        self.cursor = len(text)
        self.que = SENTINEL * QUEUE_SIZE
        self.delay_key = False
        self.delay_timer = 0
        self.delay_out = ""
        self.last_delay_out = ""
        self.flag_left = False

    # ------------------------------------------------------------------
    # Small model helpers
    # ------------------------------------------------------------------
    def _reque(self, value: str) -> None:
        self.que = (self.que + value)[-QUEUE_SIZE:]

    def _model(self, action: Action) -> None:
        """Apply an action to the shadow copy of the screen text."""

        if action.kind == "text":
            self.text = self.text[: self.cursor] + action.text + self.text[self.cursor :]
            self.cursor += len(action.text)
        elif action.kind == "enter":
            self.text = self.text[: self.cursor] + "\n" + self.text[self.cursor :]
            self.cursor += 1
        elif action.kind == "backspace":
            for _ in range(action.count):
                if self.cursor > 0:
                    self.text = self.text[: self.cursor - 1] + self.text[self.cursor :]
                    self.cursor -= 1
        elif action.kind == "left":
            self.cursor = max(0, self.cursor - action.count)
        elif action.kind == "right":
            self.cursor = min(len(self.text), self.cursor + action.count)
        else:  # pragma: no cover - internal programming error
            raise ValueError(f"Unknown action kind: {action.kind}")

    def _emit(self, actions: list[Action], action: Action) -> None:
        if action.kind == "text" and not action.text:
            return
        if action.kind not in ("text", "enter") and action.count <= 0:
            return
        actions.append(action)
        self._model(action)

    def _emit_text(self, actions: list[Action], value: str) -> None:
        self._emit(actions, Action("text", text=value))

    def _emit_key(self, actions: list[Action], kind: str, count: int = 1) -> None:
        self._emit(actions, Action(kind, count=count))

    def insert_plain(self, value: str) -> Action:
        """Insert pass-through text (for example ',' or '.') into the model.

        It is deliberately not added to the Bangla sequence queue.
        """

        action = Action("text", text=value)
        self._model(action)
        return action

    # ------------------------------------------------------------------
    # Key processing
    # ------------------------------------------------------------------
    def feed(
        self,
        vk: int,
        *,
        shift: bool = False,
        ctrl: bool = False,
        alt: bool = False,
    ) -> FeedResult:
        """Process one key press and return the actions it produces.

        vk is a Windows virtual-key code (for example 74 for J).
        Ctrl/Alt combinations are passed through untouched; the caller owns
        the layout-switch shortcut.
        """

        actions: list[Action] = []
        if ctrl or alt:
            return FeedResult(False, ())

        if vk == VK_BACK:
            self._reque(SENTINEL)
            self._emit_key(actions, "backspace")
            return FeedResult(False, tuple(actions))

        if vk == VK_RETURN:
            self._reque("\r\n")
            self._emit_key(actions, "enter")
            return FeedResult(False, tuple(actions))

        keys = self.layout.keys
        if VK_SPACE not in keys and vk == VK_SPACE:
            self._reque(" ")

        handled = False
        key = keys.get(vk)

        if key is not None:
            if shift:
                handled = self._handle_shift(actions, key)
            else:
                handled = self._handle_normal(actions, key)

        if self.layout.juks:
            self._apply_juk_rules(actions)

        # A delayed vowel that was not consumed by the next key is now safe
        # to place after that key (this is what makes "ে" + consonant work).
        if self.delay_key and self.delay_timer == 4:
            self._reque(self.delay_out)
            self._emit_text(actions, self.delay_out)
            self.delay_key = False

        return FeedResult(handled, tuple(actions))

    def _handle_shift(self, actions: list[Action], key) -> bool:
        option = key.shift_option

        if option.startswith("DeInc"):
            if not self.delay_key and self.delay_timer == 4:
                self.delay_key = True
                self.delay_timer = 4 + self._inc_value(option)
                self._emit_key(actions, "backspace")
        elif option == "MoveL":
            self._emit_key(actions, "left")
            self.flag_left = True

        if option == "Delay":
            if self.delay_timer == 5:
                self.last_delay_out = self.delay_out
            self.delay_key = True
            self.delay_timer = 5
            self.delay_out = key.shift
            self._reque(self.delay_out)
            handled = True
        else:
            value = key.shift
            if self.flag_left:
                try:
                    if len(self.que) < 2:
                        raise ValueError("queue too short")
                    self.que = (self.que[:-2] + value + self.que[-2:])[-QUEUE_SIZE:]
                except Exception:
                    # The original ignores an error in this rearrangement.
                    pass
            else:
                self._reque(value)
            self._emit_text(actions, value)
            if self.delay_timer > 0:
                self.delay_timer -= 1
            handled = True

        if option == "MoveL":
            self._emit_key(actions, "right")
            self.flag_left = False
        if option == "Xtra":
            self._reque(ZWNJ)
        return handled

    def _handle_normal(self, actions: list[Action], key) -> bool:
        option = key.normal_option

        if option.startswith("DeInc"):
            if not self.delay_key and self.delay_timer == 4:
                self.delay_key = True
                self.delay_timer = 4 + self._inc_value(option)
                self._emit_key(actions, "backspace")
        elif option == "MoveL":
            self._emit_key(actions, "left")

        if option == "Delay":
            if self.delay_timer == 5:
                self.last_delay_out = self.delay_out
            self.delay_key = True
            self.delay_timer = 5
            self.delay_out = key.normal
            self._reque(self.delay_out)
            handled = True
        else:
            value = key.normal
            if option == "MoveL":
                try:
                    if len(self.que) < 1:
                        raise ValueError("queue too short")
                    self.que = (self.que[:-1] + value + self.que[-1:])[-QUEUE_SIZE:]
                except Exception:
                    pass
            else:
                self._reque(value)
            self._emit_text(actions, value)
            if self.delay_timer > 0:
                self.delay_timer -= 1
            handled = True

        if option == "MoveL":
            self._emit_key(actions, "right")
        if option == "Xtra":
            self._reque(ZWNJ)
        return handled

    @staticmethod
    def _inc_value(option: str) -> int:
        try:
            return int(option[-1])
        except (ValueError, IndexError):
            return 0

    def _apply_juk_rules(self, actions: list[Action]) -> None:
        """Replace the longest matching suffix and repeat on the new text.

        This mirrors the original engine: try lengths from longest to 2,
        perform the replacement, then continue checking shorter suffixes of
        the updated queue.
        """

        length = self.layout.max_juk_len
        while length >= 2:
            suffix = self.que[-length:]
            if suffix in self.layout.juks:
                if self.delay_timer == 5:
                    length -= 1
                if self.delay_timer == 3:
                    self.last_delay_out = ""
                    self.delay_out = ""
                if ZWNJ in suffix:
                    length -= 1

                # Remove the characters already shown for this sequence.
                self._emit_key(actions, "backspace", length)

                out = self.layout.juks[suffix]
                if not out.endswith(self.last_delay_out):
                    if (
                        self.delay_key
                        and len(self.last_delay_out) > 0
                        and self.delay_timer == 5
                    ):
                        self.delay_key = False
                        self._emit_text(actions, self.last_delay_out)
                        self.last_delay_out = ""
                    elif self.delay_key and self.delay_timer == 4:
                        self.delay_key = False
                        self._emit_text(actions, self.delay_out)
                        self.delay_out = ""
                else:
                    self.last_delay_out = ""
                    if self.delay_timer == 4:
                        self._emit_text(actions, self.delay_out)
                        self.delay_out = ""

                if self.delay_timer == 5 and self.delay_key:
                    self.delay_key = False
                self._emit_text(actions, out)
                self._reque(out)
                self.delay_key = False
                self.delay_timer = 0
            length -= 1
