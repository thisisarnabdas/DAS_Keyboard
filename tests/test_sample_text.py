# SPDX-License-Identifier: AGPL-3.0-or-later
"""Full-text check against the supplied Bangla essay.

The test turns each Bangla word into the Classic key presses a person would
type, feeds those keys to TypingEngine, and compares the result with the
supplied text. Commas are passed through like a physical unmapped key.

The supplied text stores ড়, ঢ় and য় in decomposed form (base + nukta), while
the Unicode layout XML produces the precomposed forms. They are canonically
equivalent, so the comparison uses NFC/NFD normalization.
"""

from __future__ import annotations

import collections
import unicodedata
import unittest
from pathlib import Path

from das_keyboard.engine import TypingEngine
from das_keyboard.layout import load_unicode_layout

SAMPLE_PATH = Path(__file__).resolve().parent.parent / "testdata" / "sample_text.txt"
LAYOUT = load_unicode_layout()


def k(ch: str, shift: bool = False) -> tuple[int, bool]:
    """Return (virtual-key code, shift) for a layout key name."""

    if ch == "\\":
        return 220, shift
    return ord(ch.upper()), shift


# Key presses for Bangla consonants. The Unicode layout maps the three nukta
# letters to their precomposed code points; NFC normalization makes them equal
# to the decomposed forms in the input text.
CONSONANT_KEYS = {
    "ক": k("j"),
    "খ": k("j", True),
    "গ": k("o"),
    "ঘ": k("o", True),
    "ঙ": k("q"),
    "চ": k("y"),
    "ছ": k("y", True),
    "জ": k("u"),
    "ঝ": k("u", True),
    "ঞ": k("i", True),
    "ট": k("t"),
    "ঠ": k("t", True),
    "ড": k("e"),
    "ঢ": k("e", True),
    "ণ": k("b", True),
    "ত": k("k"),
    "থ": k("k", True),
    "দ": k("l"),
    "ধ": k("l", True),
    "ন": k("b"),
    "প": k("r"),
    "ফ": k("r", True),
    "ব": k("h"),
    "ভ": k("h", True),
    "ম": k("m"),
    "য": k("w"),
    "র": k("v"),
    "ল": k("v", True),
    "শ": k("m", True),
    "ষ": k("n", True),
    "স": k("n"),
    "হ": k("i"),
    "ড়": k("p"),
    "ঢ়": k("p", True),
    "য়": k("w", True),
}

INDEPENDENT_VOWEL_KEYS = {
    "অ": [k("f", True)],
    "আ": [k("g"), k("f")],
    "ই": [k("g"), k("d")],
    "ঈ": [k("g"), k("d", True)],
    "উ": [k("g"), k("s")],
    "ঊ": [k("g"), k("s", True)],
    "ঋ": [k("g"), k("a")],
    "এ": [k("g"), k("c")],
    "ঐ": [k("g"), k("c", True)],
    "ঔ": [k("g"), k("x", True)],
    "ও": [k("x")],
}

PREFIX_VOWEL_KEYS = {
    "ি": k("d"),
    "ে": k("c"),
    "ৈ": k("c", True),
}

SUFFIX_VOWEL_KEYS = {
    "া": k("f"),
    "ী": k("d", True),
    "ু": k("s"),
    "ূ": k("s", True),
    "ৃ": k("a"),
    "ৗ": k("x", True),
}

SIGN_KEYS = {
    "ঁ": k("7", True),
    "ং": k("q", True),
    "ঃ": k("\\", True),
}

DECOMPOSED_NUKTA = {
    ("ড", "\u09bc"): "ড়",
    ("ঢ", "\u09bc"): "ঢ়",
    ("য", "\u09bc"): "য়",
}


def _is_consonant(ch: str) -> bool:
    return len(ch) == 1 and "\u0995" <= ch <= "\u09b9"


def _parse_consonant_unit(text: str, index: int) -> tuple[str, int]:
    base = text[index]
    index += 1
    if index < len(text) and text[index] == "\u09bc":
        return DECOMPOSED_NUKTA[(base, "\u09bc")], index + 1
    return base, index


def convert_word_to_keys(word_nfd: str) -> list[tuple[int, bool]]:
    """Derive the Classic key presses that produce one normalized Bangla word."""

    keys: list[tuple[int, bool]] = []
    index = 0
    length = len(word_nfd)

    while index < length:
        ch = word_nfd[index]

        if ch in INDEPENDENT_VOWEL_KEYS:
            keys.extend(INDEPENDENT_VOWEL_KEYS[ch])
            index += 1
            while index < length and word_nfd[index] in SIGN_KEYS:
                keys.append(SIGN_KEYS[word_nfd[index]])
                index += 1
            continue

        if ch == "ৎ":
            keys.append(k("\\"))
            index += 1
            continue

        if ch in SIGN_KEYS:
            keys.append(SIGN_KEYS[ch])
            index += 1
            continue

        if not _is_consonant(ch):
            raise ValueError(f"Unsupported character {ch!r} in {word_nfd!r}")

        # Collect the consonant cluster (including nukta forms).
        units = []
        unit, index = _parse_consonant_unit(word_nfd, index)
        units.append(unit)
        while (
            index + 1 < length
            and word_nfd[index] == "্"
            and _is_consonant(word_nfd[index + 1])
        ):
            unit, index = _parse_consonant_unit(word_nfd, index + 1)
            units.append(unit)

        # Vowel signs follow the cluster in Unicode order: prefix signs first
        # (ি ে ৈ), then a suffix sign (া ী ু ূ ৃ ৗ).
        prefix = None
        suffix = None
        if index < length and word_nfd[index] in ("ি", "ে", "ৈ"):
            prefix = word_nfd[index]
            index += 1
        if index < length and word_nfd[index] in ("া", "ী", "ু", "ূ", "ৃ", "ৗ"):
            suffix = word_nfd[index]
            index += 1

        signs = []
        while index < length and word_nfd[index] in SIGN_KEYS:
            signs.append(word_nfd[index])
            index += 1

        if prefix is not None:
            keys.append(PREFIX_VOWEL_KEYS[prefix])

        if units[0] == "র" and len(units) >= 2:
            if len(units) == 2 and units[1] == "য":
                # Plain র্য (no ZWNJ): type য, then Shift+A inserts র্ before it.
                keys.append(CONSONANT_KEYS["য"])
                keys.append(k("a", True))
            else:
                # Reph typed in logical order: র, virama, then the rest.
                keys.append(CONSONANT_KEYS["র"])
                for position, unit in enumerate(units[1:], start=1):
                    last = position == len(units) - 1
                    if unit == "র":
                        keys.append(k("z"))  # ্র
                    elif unit == "য" and last:
                        keys.append(k("z", True))  # ্য
                    else:
                        keys.append(k("g"))
                        keys.append(CONSONANT_KEYS[unit])
        else:
            keys.append(CONSONANT_KEYS[units[0]])
            for position, unit in enumerate(units[1:], start=1):
                last = position == len(units) - 1
                if unit == "র":
                    keys.append(k("z"))  # ্র
                elif unit == "য" and last:
                    keys.append(k("z", True))  # ্য
                else:
                    keys.append(k("g"))
                    keys.append(CONSONANT_KEYS[unit])

        if suffix is not None:
            keys.append(SUFFIX_VOWEL_KEYS[suffix])
        for sign in signs:
            keys.append(SIGN_KEYS[sign])

    return keys


def check_text(text: str) -> dict:
    """Type text through the engine and return match statistics."""

    target_nfd = unicodedata.normalize("NFD", text)
    engine = TypingEngine(LAYOUT)
    counts = collections.Counter()
    actions = collections.Counter()
    feed_calls = 0
    pass_through = 0
    words = 0
    index = 0

    def feed(vk: int, shift: bool = False) -> None:
        nonlocal feed_calls
        feed_calls += 1
        result = engine.feed(vk, shift=shift)
        for action in result.actions:
            actions[action.kind] += 1

    while index < len(target_nfd):
        ch = target_nfd[index]
        if ch == " ":
            counts["space"] += 1
            feed(32)
            index += 1
        elif ch == "\n":
            counts["newline"] += 1
            feed(13)
            index += 1
        elif ch == ",":
            counts["comma"] += 1
            engine.insert_plain(",")
            pass_through += 1
            index += 1
        elif ch == "।":
            counts["danda"] += 1
            feed(71, shift=True)
            index += 1
        else:
            end = index
            while end < len(target_nfd) and target_nfd[end] not in " \n,।":
                end += 1
            words += 1
            for vk, shift in convert_word_to_keys(target_nfd[index:end]):
                feed(vk, shift)
            index = end

    return {
        "chars": len(text),
        "nfd_chars": len(target_nfd),
        "words": words,
        "spaces": counts["space"],
        "commas": counts["comma"],
        "dandas": counts["danda"],
        "newlines": counts["newline"],
        "feed_calls": feed_calls,
        "pass_through": pass_through,
        "total_keys": feed_calls + pass_through,
        "actions": actions,
        "output": engine.text,
        "nfc_equal": unicodedata.normalize("NFC", engine.text)
        == unicodedata.normalize("NFC", text),
        "nfd_equal": unicodedata.normalize("NFD", engine.text) == target_nfd,
    }


def check_words(text: str) -> tuple[int, list[str]]:
    """Check every unique word separately; return (count, failures)."""

    words = []
    for token in text.replace("\n", " ").split(" "):
        word = token.strip(",।")
        if word and word not in words:
            words.append(word)

    failures = []
    for word in words:
        word_nfd = unicodedata.normalize("NFD", word)
        engine = TypingEngine(LAYOUT)
        for vk, shift in convert_word_to_keys(word_nfd):
            engine.feed(vk, shift=shift)
        if unicodedata.normalize("NFD", engine.text) != word_nfd:
            failures.append(word)
    return len(words), failures


class SampleTextTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = SAMPLE_PATH.read_text(encoding="utf-8")
        cls.result = check_text(cls.text)

    def test_full_text_matches_after_canonical_normalization(self):
        result = self.result
        self.assertTrue(result["nfd_equal"], "NFD forms differ")
        self.assertTrue(result["nfc_equal"], "NFC forms differ")
        self.assertEqual(result["chars"], 2588)
        self.assertEqual(result["words"], 310)
        self.assertEqual(result["spaces"], 302)
        self.assertEqual(result["commas"], 24)
        self.assertEqual(result["dandas"], 28)
        self.assertEqual(result["newlines"], 14)
        self.assertEqual(result["feed_calls"], 2510)
        self.assertEqual(result["pass_through"], 24)
        self.assertEqual(result["total_keys"], 2534)
        self.assertEqual(result["actions"]["text"], 2619)
        self.assertEqual(result["actions"]["backspace"], 138)
        self.assertEqual(result["actions"]["enter"], 14)
        self.assertEqual(result["actions"]["left"], 5)
        self.assertEqual(result["actions"]["right"], 5)

    def test_every_unique_word_matches(self):
        count, failures = check_words(self.text)
        self.assertEqual(count, 275)
        self.assertEqual(failures, [])

    def test_target_text_uses_decomposed_nukta_letters(self):
        # The supplied text is not byte-identical to the layout output because
        # it uses base + nukta, while the XML maps precomposed forms.
        self.assertIn("\u09a1\u09bc", self.text)
        self.assertNotIn("\u09dc", self.text)
        self.assertNotIn("\u09df", self.text)
        self.assertFalse(self.result["output"] == self.text)
        self.assertEqual(len(self.result["output"]), 2558)


if __name__ == "__main__":
    unittest.main()
