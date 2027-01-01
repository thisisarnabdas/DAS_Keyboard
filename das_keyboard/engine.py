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


@dataclass(frozen=True, slots=True)
class Action:
    """One low-level output action.

    kind is "text", "backspace", "left", "right", or "enter".
    For "text", text holds the characters to insert.
    For the other kinds, count is the number of times to perform the key.
    """

    kind: str
    text: str = ""
    count: int = 1


@dataclass(frozen=True, slots=True)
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

    _CHUNK_LIMIT = 4096

    def __init__(self, layout: Layout, initial_text: str = "") -> None:
        self.layout = layout
        self._has_juks = bool(layout.juks)
        self._juk_lengths = frozenset(len(key) for key in layout.juks)
        self._juk_last_chars = frozenset(key[-1] for key in layout.juks)
        self._text_actions: dict[str, Action] = {}
        self._key_actions: dict[tuple[str, int], Action] = {}
        self.reset(initial_text)

    def reset(self, text: str = "") -> None:
        """Clear all typing state and start with text already on screen."""

        self._chunks = [text] if text else []
        self._length = len(text)
        self._text_cache: str | None = text if text else ""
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
    @property
    def text(self) -> str:
        """Return the shadow screen text, rebuilding only when read."""

        cached = self._text_cache
        if cached is not None:
            return cached
        chunks = self._chunks
        if not chunks:
            cached = ""
        elif len(chunks) == 1:
            cached = chunks[0]
        else:
            cached = "".join(chunks)
        self._text_cache = cached
        return cached

    @text.setter
    def text(self, value: str) -> None:
        self._chunks = [value] if value else []
        self._length = len(value)
        self._text_cache = value
        if hasattr(self, "cursor") and self.cursor > self._length:
            self.cursor = self._length

    def _reque(self, value: str) -> None:
        size = len(value)
        if size >= QUEUE_SIZE:
            self.que = value[-QUEUE_SIZE:]
        elif size:
            self.que = self.que[-(QUEUE_SIZE - size):] + value

    def _flatten(self) -> str:
        chunks = self._chunks
        if not chunks:
            value = ""
        elif len(chunks) == 1:
            value = chunks[0]
        else:
            value = "".join(chunks)
        self._chunks = [value] if value else []
        self._text_cache = value
        return value

    def _append_text(self, value: str) -> None:
        if not value:
            return
        self._chunks.append(value)
        self._length += len(value)
        self._text_cache = None
        if len(self._chunks) >= self._CHUNK_LIMIT:
            self._flatten()

    def _insert_middle(self, value: str) -> None:
        text = self.text
        cursor = self.cursor
        updated = text[:cursor] + value + text[cursor:]
        self._chunks = [updated] if updated else []
        self._length = len(updated)
        self._text_cache = updated

    def _delete_end(self, count: int) -> None:
        remaining = count
        chunks = self._chunks
        while remaining > 0:
            last = chunks[-1]
            last_length = len(last)
            if last_length <= remaining:
                chunks.pop()
                remaining -= last_length
            else:
                chunks[-1] = last[: last_length - remaining]
                break
        self._length -= count
        self._text_cache = None

    def _model(self, action: Action) -> None:
        """Apply an action to the shadow copy of the screen text."""

        kind = action.kind
        if kind == "text":
            value = action.text
            if not value:
                return
            if self.cursor == self._length:
                self._append_text(value)
                self.cursor = self._length
            else:
                self._insert_middle(value)
                self.cursor += len(value)
        elif kind == "enter":
            if self.cursor == self._length:
                self._append_text("\n")
                self.cursor = self._length
            else:
                self._insert_middle("\n")
                self.cursor += 1
        elif kind == "backspace":
            count = action.count
            cursor = self.cursor
            if count <= 0 or cursor <= 0:
                return
            if count > cursor:
                count = cursor
            if cursor == self._length:
                self._delete_end(count)
                self.cursor = cursor - count
            else:
                text = self.text
                updated = text[: cursor - count] + text[cursor:]
                self._chunks = [updated] if updated else []
                self._length = len(updated)
                self._text_cache = updated
                self.cursor = cursor - count
        elif kind == "left":
            self.cursor = max(0, self.cursor - action.count)
        elif kind == "right":
            cursor = self.cursor + action.count
            length = self._length
            self.cursor = length if cursor > length else cursor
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
        if not value:
            return
        cache = self._text_actions
        action = cache.get(value)
        if action is None:
            action = Action("text", text=value)
            cache[value] = action
        actions.append(action)
        if self.cursor == self._length:
            chunks = self._chunks
            chunks.append(value)
            length = self._length + len(value)
            self._length = length
            self._text_cache = None
            self.cursor = length
            if len(chunks) >= self._CHUNK_LIMIT:
                self._flatten()
        else:
            self._insert_middle(value)
            self.cursor += len(value)

    def _emit_key(self, actions: list[Action], kind: str, count: int = 1) -> None:
        if count <= 0:
            return
        cache = self._key_actions
        cache_key = (kind, count)
        action = cache.get(cache_key)
        if action is None:
            action = Action(kind, count=count)
            cache[cache_key] = action
        actions.append(action)
        self._model(action)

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

        if ctrl or alt:
            return FeedResult(False, ())
        actions: list[Action] = []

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
                if not key.shift_option and not self.flag_left:
                    value = key.shift
                    self._reque(value)
                    self._emit_text(actions, value)
                    if self.delay_timer > 0:
                        self.delay_timer -= 1
                    handled = True
                else:
                    handled = self._handle_shift(actions, key)
            elif not key.normal_option:
                value = key.normal
                self._reque(value)
                self._emit_text(actions, value)
                if self.delay_timer > 0:
                    self.delay_timer -= 1
                handled = True
            else:
                handled = self._handle_normal(actions, key)

        if self._has_juks and self.que[-1] in self._juk_last_chars:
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
        if not option and not self.flag_left:
            value = key.shift
            self._reque(value)
            self._emit_text(actions, value)
            if self.delay_timer > 0:
                self.delay_timer -= 1
            return True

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
        if not option:
            value = key.normal
            self._reque(value)
            self._emit_text(actions, value)
            if self.delay_timer > 0:
                self.delay_timer -= 1
            return True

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

        if self.que[-1] not in self._juk_last_chars:
            return
        juks = self.layout.juks
        lengths = self._juk_lengths
        length = self.layout.max_juk_len
        while length >= 2:
            if length in lengths:
                suffix = self.que[-length:]
                if suffix in juks:
                    if self.delay_timer == 5:
                        length -= 1
                    if self.delay_timer == 3:
                        self.last_delay_out = ""
                        self.delay_out = ""
                    if ZWNJ in suffix:
                        length -= 1

                    # Remove the characters already shown for this sequence.
                    self._emit_key(actions, "backspace", length)

                    out = juks[suffix]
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
