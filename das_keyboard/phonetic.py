# SPDX-License-Identifier: AGPL-3.0-or-later
"""Small offline phonetic transliteration engine for phonetic mode.

It is intentionally compact. Roman letters are transliterated as a word is
typed, and the current word is redrawn with Backspace/Unicode actions.
"""

from __future__ import annotations

from .engine import Action, FeedResult

# Longest Roman tokens first.
_CONSONANT_TOKENS: tuple[tuple[str, str], ...] = tuple(
    sorted(
        {
            "ksh": "ক্ষ",
            "chh": "ছ",
            "ch": "চ",
            "kh": "খ",
            "gh": "ঘ",
            "ng": "ং",
            "jh": "ঝ",
            "th": "থ",
            "dh": "ধ",
            "ph": "ফ",
            "bh": "ভ",
            "sh": "শ",
            "zh": "ঝ",
            "gn": "জ্ঞ",
            "tt": "ট",
            "tth": "ঠ",
            "dd": "ড",
            "ddh": "ঢ",
            "nn": "ণ",
            "ss": "ষ",
            "k": "ক",
            "g": "গ",
            "c": "চ",
            "j": "জ",
            "t": "ত",
            "d": "দ",
            "n": "ন",
            "p": "প",
            "f": "ফ",
            "b": "ব",
            "v": "ভ",
            "m": "ম",
            "z": "জ",
            "r": "র",
            "l": "ল",
            "s": "স",
            "h": "হ",
            "y": "য়",
            "w": "ও",
            "x": "ক্স",
            "q": "ক",
        }.items(),
        key=lambda item: -len(item[0]),
    )
)

_VOWELS = {
    "oi": ("ঐ", "ৈ"),
    "ou": ("ঔ", "ৌ"),
    "ri": ("ঋ", "ৃ"),
    "a": ("আ", "া"),
    "i": ("ই", "ি"),
    "u": ("উ", "ু"),
    "e": ("এ", "ে"),
    "o": ("ও", "ো"),
}
_VOWEL_TOKENS: tuple[tuple[str, str, str], ...] = tuple(
    sorted(
        ((token, forms[0], forms[1]) for token, forms in _VOWELS.items()),
        key=lambda item: -len(item[0]),
    )
)

_BANGLA_DIGITS = "০১২৩৪৫৬৭৮৯"


def transliterate(word: str) -> str:
    """Transliterate one lowercase Roman word into Bengali script."""

    if not word:
        return ""
    out: list[str] = []
    index = 0
    after_consonant = False
    length = len(word)

    while index < length:
        matched = False
        for token, independent, matra in _VOWEL_TOKENS:
            if word.startswith(token, index):
                if after_consonant:
                    if token == "o":
                        # Medial 'o' is usually the inherent vowel; final 'o'
                        # takes the o-kar sign (kemon -> কেমন, bhalo -> ভালো).
                        if index + 1 >= length:
                            out.append(matra)
                    else:
                        out.append(matra)
                else:
                    out.append(independent)
                index += len(token)
                after_consonant = False
                matched = True
                break
        if matched:
            continue

        for token, bengali in _CONSONANT_TOKENS:
            if word.startswith(token, index):
                out.append(bengali)
                index += len(token)
                after_consonant = True
                matched = True
                break
        if matched:
            continue

        out.append(word[index])
        index += 1
        after_consonant = False

    return "".join(out)


class PhoneticEngine:
    """IME-like phonetic engine returning the same FeedResult type as TypingEngine."""

    def __init__(self) -> None:
        self.reset()

    def reset(self, text: str = "") -> None:
        self.text = text
        self.cursor = len(text)
        self._roman = ""
        self._shown = ""

    def _emit_replace(self, actions: list[Action], new_text: str) -> None:
        if self._shown:
            count = len(self._shown)
            actions.append(Action("backspace", count=count))
            start = max(0, self.cursor - count)
            self.text = self.text[:start] + self.text[self.cursor:]
            self.cursor = start
        if new_text:
            actions.append(Action("text", text=new_text))
            self.text = self.text[: self.cursor] + new_text + self.text[self.cursor:]
            self.cursor += len(new_text)
        self._shown = new_text

    def _emit_boundary(self, actions: list[Action], value: str) -> None:
        self._roman = ""
        self._shown = ""
        if value == "\n":
            actions.append(Action("enter"))
            self.text = self.text[: self.cursor] + "\n" + self.text[self.cursor:]
            self.cursor += 1
        else:
            actions.append(Action("text", text=value))
            self.text = self.text[: self.cursor] + value + self.text[self.cursor:]
            self.cursor += len(value)

    def feed(self, vk: int, *, shift: bool = False, ctrl: bool = False, alt: bool = False) -> FeedResult:
        if ctrl or alt:
            return FeedResult(False, ())
        actions: list[Action] = []

        if vk == 71 and shift:  # Shift+G -> danda
            self._emit_boundary(actions, "।")
            return FeedResult(True, tuple(actions))

        if 65 <= vk <= 90:  # A-Z
            letter = chr(vk).lower()
            self._roman += letter
            self._emit_replace(actions, transliterate(self._roman))
            return FeedResult(True, tuple(actions))

        if vk == 8:  # Backspace
            if self._roman:
                self._roman = self._roman[:-1]
                self._emit_replace(actions, transliterate(self._roman))
            else:
                actions.append(Action("backspace"))
                if self.cursor > 0:
                    self.text = self.text[: self.cursor - 1] + self.text[self.cursor:]
                    self.cursor -= 1
            return FeedResult(True, tuple(actions))

        if vk == 13:
            self._emit_boundary(actions, "\n")
            return FeedResult(True, tuple(actions))

        if vk == 32:
            self._emit_boundary(actions, " ")
            return FeedResult(True, tuple(actions))

        if vk == 188:
            self._emit_boundary(actions, ",")
            return FeedResult(True, tuple(actions))

        if vk == 190:
            self._emit_boundary(actions, ".")
            return FeedResult(True, tuple(actions))

        if 48 <= vk <= 57:
            self._emit_boundary(actions, _BANGLA_DIGITS[vk - 48])
            return FeedResult(True, tuple(actions))

        return FeedResult(False, ())
