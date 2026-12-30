# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests for the compact phonetic mode."""

from __future__ import annotations

import unittest

from das_keyboard.engine import Action
from das_keyboard.phonetic import PhoneticEngine, transliterate


class TransliterateTests(unittest.TestCase):
    def test_common_words(self):
        self.assertEqual(transliterate("ami"), "আমি")
        self.assertEqual(transliterate("bangla"), "বাংলা")
        self.assertEqual(transliterate("tumi"), "তুমি")
        self.assertEqual(transliterate("bhalo"), "ভালো")
        self.assertEqual(transliterate("kemon"), "কেমন")
        self.assertEqual(transliterate("bangladesh"), "বাংলাদেশ")
        self.assertEqual(transliterate(""), "")

    def test_aspirated_consonants(self):
        self.assertEqual(transliterate("kh"), "খ")
        self.assertEqual(transliterate("gh"), "ঘ")
        self.assertEqual(transliterate("chh"), "ছ")
        self.assertEqual(transliterate("jh"), "ঝ")
        self.assertEqual(transliterate("th"), "থ")
        self.assertEqual(transliterate("dh"), "ধ")
        self.assertEqual(transliterate("ph"), "ফ")
        self.assertEqual(transliterate("bh"), "ভ")
        self.assertEqual(transliterate("sh"), "শ")

    def test_vowel_signs_and_independent_vowels(self):
        self.assertEqual(transliterate("i"), "ই")
        self.assertEqual(transliterate("ki"), "কি")
        self.assertEqual(transliterate("ka"), "কা")
        self.assertEqual(transliterate("ku"), "কু")
        self.assertEqual(transliterate("ke"), "কে")
        self.assertEqual(transliterate("ko"), "কো")
        self.assertEqual(transliterate("oi"), "ঐ")
        self.assertEqual(transliterate("ou"), "ঔ")


class PhoneticEngineTests(unittest.TestCase):
    def feed_all(self, engine: PhoneticEngine, keys):
        actions = []
        for vk, shift in keys:
            result = engine.feed(vk, shift=shift)
            self.assertTrue(result.consume)
            actions.extend(result.actions)
        return actions

    @staticmethod
    def letters(text: str):
        return [(ord(ch.upper()), False) for ch in text]

    def test_incremental_word_and_space(self):
        engine = PhoneticEngine()
        actions = self.feed_all(engine, self.letters("ami") + [(32, False)])
        self.assertEqual(engine.text, "আমি ")
        self.assertTrue(any(a.kind == "backspace" for a in actions))
        self.assertEqual(actions[-1], Action("text", text=" "))

    def test_two_words(self):
        engine = PhoneticEngine()
        self.feed_all(engine, self.letters("ami") + [(32, False)] + self.letters("bangla"))
        self.assertEqual(engine.text, "আমি বাংলা")

    def test_backspace_edits_current_roman_word(self):
        engine = PhoneticEngine()
        self.feed_all(engine, self.letters("am"))
        self.assertEqual(engine.text, "আম")
        self.feed_all(engine, self.letters("i"))
        self.assertEqual(engine.text, "আমি")
        self.feed_all(engine, [(8, False)])
        self.assertEqual(engine.text, "আম")
        self.feed_all(engine, [(8, False)])  # "a" -> "আ"
        self.assertEqual(engine.text, "আ")
        self.feed_all(engine, [(8, False)])  # empty roman -> delete committed
        self.assertEqual(engine.text, "")

    def test_boundaries_digits_and_danda(self):
        engine = PhoneticEngine()
        self.feed_all(engine, self.letters("ami") + [(188, False), (32, False), (190, False)])
        self.assertEqual(engine.text, "আমি, .")
        self.feed_all(engine, [(49, False), (71, True), (13, False)])
        self.assertEqual(engine.text, "আমি, .১।\n")

    def test_ctrl_alt_pass_through(self):
        engine = PhoneticEngine()
        result = engine.feed(ord("A"), ctrl=True)
        self.assertFalse(result.consume)
        self.assertEqual(result.actions, ())
        self.assertEqual(engine.text, "")


if __name__ == "__main__":
    unittest.main()
