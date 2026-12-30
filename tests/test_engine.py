# SPDX-License-Identifier: AGPL-3.0-or-later
"""Unit tests for layout.py and engine.py against the bundled XML."""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import das_keyboard.layout as layout_module
from das_keyboard.engine import Action, TypingEngine
from das_keyboard.layout import (
    CLASSIC_LAYOUT_FILE,
    UNICODE_LAYOUT_FILE,
    default_layouts_dir,
    load_classic_layout,
    load_unicode_layout,
)

PUNCTUATION_VK = {
    "\\": 220,
    "-": 189,
    "`": 192,
    "'": 222,
    ".": 190,
    ",": 188,
    "/": 191,
    ";": 186,
    "[": 219,
    "]": 221,
    "=": 187,
}
SPECIAL_VK = {"SP": 32, "BS": 8, "ENT": 13}


def token_to_key(token: str) -> tuple[int, bool]:
    shift = token.startswith("S+")
    name = token[2:] if shift else token
    if name in SPECIAL_VK:
        return SPECIAL_VK[name], shift
    if len(name) == 1 and name.isalnum() and name.isascii():
        return ord(name.upper()), shift
    return PUNCTUATION_VK[name], shift


def type_keys(layout, *tokens: str, initial_text: str = "") -> TypingEngine:
    engine = TypingEngine(layout, initial_text=initial_text)
    for token in tokens:
        vk, shift = token_to_key(token)
        engine.feed(vk, shift=shift)
    return engine


class LayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.unicode_layout = load_unicode_layout()
        cls.classic_layout = load_classic_layout()

    def test_unicode_counts_and_shortcut(self):
        layout = self.unicode_layout
        self.assertEqual(layout.name, "Unicode")
        self.assertEqual(len(layout.keys), 41)
        self.assertEqual(len(layout.juks), 35)
        self.assertEqual(layout.source_path.name, UNICODE_LAYOUT_FILE)
        self.assertTrue(layout.shortcut.ctrl)
        self.assertTrue(layout.shortcut.alt)
        self.assertFalse(layout.shortcut.shift)
        self.assertEqual(layout.shortcut.key_code, ord("V"))

    def test_classic_counts_and_shortcut(self):
        layout = self.classic_layout
        self.assertEqual(layout.name, "Classic")
        self.assertEqual(len(layout.keys), 34)
        self.assertEqual(len(layout.juks), 431)
        self.assertEqual(layout.source_path.name, CLASSIC_LAYOUT_FILE)
        self.assertTrue(layout.shortcut.ctrl)
        self.assertTrue(layout.shortcut.alt)
        self.assertFalse(layout.shortcut.shift)
        self.assertEqual(layout.shortcut.key_code, ord("B"))

    def test_key_options_are_parsed(self):
        keys = self.unicode_layout.keys
        self.assertEqual((keys[67].normal, keys[67].shift), ("ে", "ৈ"))
        self.assertEqual((keys[67].normal_option, keys[67].shift_option), ("Delay", "Delay"))
        self.assertEqual(keys[68].normal_option, "Delay")
        self.assertEqual(keys[68].shift_option, "")
        self.assertEqual((keys[90].normal_option, keys[90].shift_option), ("DeInc1", "DeInc1"))
        self.assertEqual(keys[71].normal_option, "DeInc2")
        self.assertEqual(keys[65].shift_option, "MoveL")
        self.assertEqual(keys[86].normal_option, "Xtra")

    def test_juk_rules_are_longest_first_and_preserve_spaces(self):
        rules = self.unicode_layout.juk_rules
        self.assertEqual(rules[0].seq, "র\u200cে্য")
        self.assertEqual(len(rules[0].seq), 5)
        lengths = [len(rule.seq) for rule in rules]
        self.assertEqual(lengths, sorted(lengths, reverse=True))
        self.assertEqual(self.unicode_layout.juks[" ”"], " “")
        self.assertEqual(self.unicode_layout.juks["ো"], "ো")
        self.assertEqual(len(self.classic_layout.juk_rules), 431)
        self.assertEqual(self.classic_layout.max_juk_len, 4)

    def test_default_layouts_dir_is_bundled(self):
        found = default_layouts_dir()
        self.assertEqual(found, layout_module.bundled_layouts_dir())
        self.assertEqual(found, self.unicode_layout.source_path.parent)
        self.assertTrue((found / UNICODE_LAYOUT_FILE).is_file())
        self.assertTrue((found / CLASSIC_LAYOUT_FILE).is_file())

    def test_bundled_layouts_are_included_for_standalone_installs(self):
        bundled = layout_module.bundled_layouts_dir()
        self.assertTrue((bundled / UNICODE_LAYOUT_FILE).is_file())
        self.assertTrue((bundled / CLASSIC_LAYOUT_FILE).is_file())
        self.assertEqual(len(load_unicode_layout(bundled).keys), 41)
        self.assertEqual(len(load_classic_layout(bundled).juks), 431)

    def test_external_layout_locations_are_ignored(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            external = root / "external" / "Layouts"
            external.mkdir(parents=True)
            (external / UNICODE_LAYOUT_FILE).write_text("<KeyLayout/>", encoding="utf-8")
            (external / CLASSIC_LAYOUT_FILE).write_text("<KeyLayout/>", encoding="utf-8")
            exe_dir = root / "Program Files" / "DAS Keyboard"
            exe_dir.mkdir(parents=True)
            exe = exe_dir / "DAS Keyboard.exe"
            exe.write_bytes(b"MZ")
            beside_exe = exe_dir / "Layouts"
            beside_exe.mkdir()
            (beside_exe / UNICODE_LAYOUT_FILE).write_text("<KeyLayout/>", encoding="utf-8")
            (beside_exe / CLASSIC_LAYOUT_FILE).write_text("<KeyLayout/>", encoding="utf-8")
            (exe_dir / "layouts_dir.txt").write_text(str(external), encoding="utf-8")
            bundled = root / "internal" / "assets" / "layouts"
            shutil.copytree(
                Path(__file__).resolve().parent.parent / "assets" / "layouts", bundled
            )
            with mock.patch.dict(
                os.environ, {"DASKEY_LAYOUTS_DIR": str(external)}
            ), mock.patch.object(
                sys, "frozen", True, create=True
            ), mock.patch.object(
                sys, "executable", str(exe)
            ), mock.patch.object(
                sys,
                "_MEIPASS",
                str(root / "internal"),
                create=True,
            ):
                self.assertEqual(default_layouts_dir(), bundled)


class UnicodeTypingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.layout = load_unicode_layout()

    def assertTypes(self, expected: str, *tokens: str):
        engine = type_keys(self.layout, *tokens)
        self.assertEqual(engine.text, expected, f"tokens={tokens!r}")
        return engine

    def test_single_keys_and_shift(self):
        self.assertTypes("ক", "j")
        self.assertTypes("খ", "S+j")
        self.assertTypes("গ", "o")
        self.assertTypes("ঘ", "S+o")
        self.assertTypes("ৎ", "\\")
        self.assertTypes("ঃ", "S+\\")
        self.assertTypes("১", "1")
        self.assertTypes("৳", "S+4")
        self.assertTypes("’", "'")
        self.assertTypes("”", "S+'")

    def test_independent_vowels(self):
        self.assertTypes("অ", "S+f")
        self.assertTypes("ও", "x")
        self.assertTypes("আ", "g", "f")
        self.assertTypes("ই", "g", "d")
        self.assertTypes("ঈ", "g", "S+d")
        self.assertTypes("উ", "g", "s")
        self.assertTypes("ঊ", "g", "S+s")
        self.assertTypes("ঋ", "g", "a")
        self.assertTypes("এ", "g", "c")
        self.assertTypes("ঐ", "g", "S+c")
        self.assertTypes("ঔ", "g", "S+x")

    def test_delayed_vowel_signs(self):
        self.assertTypes("কে", "c", "j")
        self.assertTypes("কি", "d", "j")
        self.assertTypes("কৈ", "S+c", "j")
        self.assertTypes("কো", "c", "j", "f")
        self.assertTypes("কৌ", "c", "j", "S+x")
        self.assertTypes("দীক্ষা", "l", "S+d", "j", "g", "S+n", "f")

    def test_move_left_reph(self):
        self.assertTypes("কর্ম", "j", "m", "S+a")
        self.assertTypes("কর্মী", "j", "m", "S+a", "S+d")
        self.assertTypes("সূর\u200c্য", "n", "S+s", "v", "S+z")

    def test_bangla_words(self):
        cases = {
            "বাংলা": ("h", "f", "S+q", "S+v", "f"),
            "আমি": ("g", "f", "d", "m"),
            "তুমি": ("k", "s", "d", "m"),
            "জ্ঞান": ("u", "g", "S+i", "f", "b"),
            "বিজ্ঞান": ("d", "h", "u", "g", "S+i", "f", "b"),
            "প্রকৃত": ("r", "z", "j", "a", "k"),
            "কৌশল": ("c", "j", "S+x", "S+m", "S+v"),
            "দুঃখ": ("l", "s", "S+\\", "S+j"),
            "চাঁদ": ("y", "f", "S+7", "l"),
            "কিছু": ("d", "j", "S+y", "s"),
            "পাখি": ("r", "f", "d", "S+j"),
            "ভালো": ("S+h", "f", "c", "S+v", "f"),
            "চোখ": ("c", "y", "f", "S+j"),
            "মানুষ": ("m", "f", "b", "s", "S+n"),
            "স্বাধীন": ("n", "g", "h", "f", "S+l", "S+d", "b"),
            "কষ্ট": ("j", "S+n", "g", "t"),
            "পৃথিবী": ("r", "a", "d", "S+k", "h", "S+d"),
            "দ্বিতীয়": ("d", "l", "g", "h", "k", "S+d", "S+w"),
            "বিদ্যা": ("d", "h", "l", "S+z", "f"),
            "ইত্যাদি": ("g", "d", "k", "S+z", "f", "d", "l"),
            "উৎসব": ("g", "s", "\\", "n", "h"),
            "শিক্ষা": ("d", "S+m", "j", "g", "S+n", "f"),
            "বিশ্লেষণ": ("d", "h", "c", "S+m", "g", "S+v", "S+n", "S+b"),
            "ক্ত": ("j", "g", "k"),
            "ক্তি": ("d", "j", "g", "k"),
        }
        for word, tokens in cases.items():
            with self.subTest(word=word):
                self.assertTypes(word, *tokens)

    def test_deinc1_reorders_delayed_vowel_around_ya_phala(self):
        self.assertTypes("ক্য", "j", "S+z")
        self.assertTypes("ক্যে", "c", "j", "S+z")

    def test_xtra_adds_zwnj_after_ra(self):
        self.assertTypes("র\u200c্য", "v", "S+z")
        self.assertTypes("সূর\u200c্য", "n", "S+s", "v", "S+z")

    def test_double_hasanta_becomes_visible_hasanta(self):
        self.assertTypes("\u09cd\u200c", "g", "g")

    def test_actions_for_sequence_replacement(self):
        engine = TypingEngine(self.layout)
        engine.feed(ord("G"))  # ্
        result = engine.feed(ord("F"))  # া
        self.assertTrue(result.consume)
        self.assertEqual(result.actions[0].kind, "text")
        self.assertIn(Action("backspace", count=2), result.actions)
        self.assertEqual(result.actions[-1], Action("text", text="আ"))
        self.assertEqual(engine.text, "আ")

    def test_model_tracks_caret_during_move_left(self):
        engine = TypingEngine(self.layout)
        engine.feed(ord("J"))  # ক
        engine.feed(ord("M"))  # ম
        result = engine.feed(ord("A"), shift=True)  # র্ + move left/right
        self.assertEqual([a.kind for a in result.actions], ["left", "text", "right"])
        self.assertEqual(engine.text, "কর্ম")
        self.assertEqual(engine.cursor, len(engine.text))

    def test_space_backspace_enter_and_reset(self):
        self.assertTypes("ক ক", "j", "SP", "j")
        self.assertTypes("ক\nত", "j", "ENT", "k")
        self.assertTypes("", "j", "BS")
        self.assertTypes("", "BS", "BS")
        self.assertTypes("ক", "j", "j", "BS")

        engine = type_keys(self.layout, "j", "SP")
        engine.reset("X")
        self.assertEqual(engine.text, "X")
        engine.feed(ord("J"))
        self.assertEqual(engine.text, "Xক")

        engine = TypingEngine(self.layout)
        result = engine.feed(8)
        self.assertFalse(result.consume)
        self.assertEqual(result.actions, (Action("backspace", count=1),))
        result = engine.feed(13)
        self.assertFalse(result.consume)
        self.assertEqual(result.actions, (Action("enter"),))

    def test_backspace_breaks_old_sequence(self):
        self.assertTypes("া", "g", "BS", "f")

    def test_ctrl_and_alt_pass_through(self):
        engine = TypingEngine(self.layout)
        engine.feed(ord("G"))
        result = engine.feed(ord("F"), ctrl=True)
        self.assertFalse(result.consume)
        self.assertEqual(result.actions, ())
        result = engine.feed(ord("F"), alt=True)
        self.assertFalse(result.consume)
        self.assertEqual(result.actions, ())
        self.assertEqual(engine.text, "্")
        engine.feed(ord("F"))
        self.assertEqual(engine.text, "আ")


class ClassicTypingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.layout = load_classic_layout()

    def test_classic_sequence_replacement(self):
        # KeyCode 71 is '&', KeyCode 70 is 'v'; Juk "&v" -> "Av".
        engine = TypingEngine(self.layout)
        engine.feed(71)
        self.assertEqual(engine.text, "&")
        engine.feed(70)
        self.assertEqual(engine.text, "Av")

    def test_classic_plain_keys(self):
        engine = TypingEngine(self.layout)
        engine.feed(74)  # K
        engine.feed(75)  # Z
        self.assertEqual(engine.text, "KZ")


if __name__ == "__main__":
    unittest.main()
