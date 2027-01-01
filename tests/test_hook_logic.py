# SPDX-License-Identifier: AGPL-3.0-or-later
"""Unit tests for hook modes, hotkeys, swallowing and injection batching."""

from __future__ import annotations

import queue
import unittest
from unittest import mock

import das_keyboard.global_hook as global_hook
from das_keyboard.engine import Action
from das_keyboard.global_hook import (
    INJECT_MARKER,
    KBDLLHOOKSTRUCT,
    LLKHF_ALTDOWN,
    LLKHF_INJECTED,
    WM_KEYDOWN,
    WM_KEYUP,
    GlobalDASKEYHook,
)
from das_keyboard.layout import load_classic_layout, load_unicode_layout
from das_keyboard.phonetic import PhoneticEngine


def kbd(vk: int, flags: int = 0, extra: int = 0) -> KBDLLHOOKSTRUCT:
    return KBDLLHOOKSTRUCT(vk, 0, flags, 0, extra)


class HookModeTests(unittest.TestCase):
    def setUp(self):
        self.layouts = {
            "unicode": load_unicode_layout(),
            "classic": load_classic_layout(),
        }
        self.hook = GlobalDASKEYHook(
            layouts=self.layouts,
            start_mode="english",
            hotkeys={"classic": "B", "unicode": "V", "english": "E", "voice": "M"},
            announce=False,
        )

    def tearDown(self):
        self.hook.stop()

    def drain(self):
        events = []
        while True:
            try:
                events.append(self.hook.events.get_nowait())
            except queue.Empty:
                return events

    def press(self, vk: int, *, ctrl=False, alt=False, shift=False, down=True):
        with mock.patch.object(
            self.hook, "_modifier_state", return_value=(ctrl, alt, shift)
        ):
            return self.hook._handle_key_event(kbd(vk), WM_KEYDOWN if down else WM_KEYUP)

    def test_initial_mode_is_english(self):
        self.assertEqual(self.hook.mode, "english")
        self.assertFalse(self.hook.bangla_on)
        self.assertIsNone(self.hook.engine)

    def test_set_mode_posts_only_real_changes_and_selects_engine(self):
        self.hook.set_mode("english")
        self.assertEqual(self.drain(), [])

        self.hook.set_mode("unicode")
        self.assertEqual(self.hook.mode, "unicode")
        self.assertTrue(self.hook.bangla_on)
        self.assertIs(self.hook.layout, self.layouts["unicode"])
        self.assertEqual(self.hook.engine.layout, self.layouts["unicode"])
        self.assertEqual(self.drain(), [("mode", "unicode")])

        self.hook.set_mode("unicode")
        self.assertEqual(self.drain(), [])

        self.hook.set_mode("classic")
        self.assertIs(self.hook.layout, self.layouts["classic"])
        self.assertEqual(self.hook.engine.layout, self.layouts["classic"])
        self.assertEqual(self.drain(), [("mode", "classic")])

        self.hook.set_mode("phonetic")
        self.assertIsInstance(self.hook.engine, PhoneticEngine)
        self.assertEqual(self.drain(), [("mode", "phonetic")])

        self.hook.set_mode("english")
        self.assertIsNone(self.hook.engine)
        self.assertFalse(self.hook.bangla_on)
        self.assertEqual(self.drain(), [("mode", "english")])

        with self.assertRaises(ValueError):
            self.hook.set_mode("bogus")

    def test_hotkeys_switch_directly_and_release_resets_chord(self):
        self.assertTrue(self.press(ord("B"), ctrl=True, alt=True))
        self.assertEqual(self.hook.mode, "classic")
        self.assertEqual(self.drain(), [("mode", "classic")])
        # Auto-repeat key-downs must not repeat transitions.
        self.assertTrue(self.press(ord("B"), ctrl=True, alt=True))
        self.assertEqual(self.drain(), [])
        self.assertTrue(self.press(ord("B"), ctrl=True, alt=True, down=False))
        self.assertFalse(self.press(ord("B"), ctrl=True, alt=True, down=False))

        self.assertTrue(self.press(ord("V"), ctrl=True, alt=True))
        self.assertEqual(self.hook.mode, "unicode")
        self.assertEqual(self.drain(), [("mode", "unicode")])
        self.assertTrue(self.press(ord("V"), ctrl=True, alt=True, down=False))

        self.assertTrue(self.press(ord("E"), ctrl=True, alt=True))
        self.assertEqual(self.hook.mode, "english")
        self.assertEqual(self.drain(), [("mode", "english")])
        self.assertTrue(self.press(ord("E"), ctrl=True, alt=True, down=False))

    def test_hotkey_requires_ctrl_alt_without_shift(self):
        self.assertFalse(self.press(ord("V"), ctrl=True, alt=True, shift=True))
        self.assertEqual(self.hook.mode, "english")
        self.assertFalse(self.press(ord("V"), ctrl=True, alt=False))
        self.assertEqual(self.hook.mode, "english")
        self.assertEqual(self.drain(), [])

    def test_custom_hotkeys_replace_defaults(self):
        self.hook.set_hotkeys({"classic": "K", "unicode": "U", "english": "Q", "voice": "W"})
        # Old B and M are no longer hotkeys, so they pass through with Ctrl+Alt held.
        self.assertFalse(self.press(ord("B"), ctrl=True, alt=True))
        self.assertFalse(self.press(ord("M"), ctrl=True, alt=True))
        self.assertEqual(self.hook.mode, "english")
        self.assertTrue(self.press(ord("U"), ctrl=True, alt=True))
        self.assertEqual(self.hook.mode, "unicode")
        self.assertEqual(self.drain(), [("mode", "unicode")])
        self.assertTrue(self.press(ord("U"), ctrl=True, alt=True, down=False))
        self.assertTrue(self.press(ord("K"), ctrl=True, alt=True))
        self.assertEqual(self.hook.mode, "classic")
        self.assertTrue(self.press(ord("K"), ctrl=True, alt=True, down=False))
        self.assertTrue(self.press(ord("Q"), ctrl=True, alt=True))
        self.assertEqual(self.hook.mode, "english")
        self.assertEqual(self.drain(), [("mode", "classic"), ("mode", "english")])
        self.assertTrue(self.press(ord("Q"), ctrl=True, alt=True, down=False))
        self.assertTrue(self.press(ord("W"), ctrl=True, alt=True))
        self.assertEqual(self.hook.mode, "english")
        self.assertEqual(self.drain(), [("voice", "toggle")])

    def test_voice_hotkey_toggles_once_per_press_and_keeps_mode(self):
        self.assertTrue(self.press(ord("M"), ctrl=True, alt=True))
        self.assertEqual(self.drain(), [("voice", "toggle")])
        self.assertEqual(self.hook.mode, "english")
        # Auto-repeat key-downs must not retrigger voice.
        self.assertTrue(self.press(ord("M"), ctrl=True, alt=True))
        self.assertEqual(self.drain(), [])
        self.assertTrue(self.press(ord("M"), ctrl=True, alt=True, down=False))
        self.assertFalse(self.press(ord("M"), ctrl=True, alt=True, down=False))
        self.assertEqual(self.drain(), [])
        # Voice hotkey also requires Ctrl+Alt without Shift.
        self.assertFalse(self.press(ord("M"), ctrl=True, alt=True, shift=True))
        self.assertFalse(self.press(ord("M"), ctrl=True, alt=False))
        self.assertEqual(self.drain(), [])

    def test_unicode_typing_swallows_keydown_and_keyup(self):
        self.hook.set_mode("unicode")
        self.drain()
        self.assertTrue(self.press(ord("J")))
        self.assertEqual(self.hook.engine.text, "ক")
        self.assertTrue(self.press(ord("J"), down=False))
        self.assertFalse(self.press(ord("J"), down=False))

        # Auto-repeat key-downs keep producing output and stay swallowed.
        self.assertTrue(self.press(ord("J")))
        self.assertTrue(self.press(ord("J")))
        self.assertEqual(self.hook.engine.text, "ককক")
        self.assertTrue(self.press(ord("J"), down=False))

    def test_shift_output_and_passthrough_keys(self):
        self.hook.set_mode("unicode")
        self.drain()
        self.assertTrue(self.press(ord("J"), shift=True))
        self.assertEqual(self.hook.engine.text, "খ")
        self.assertTrue(self.press(ord("J"), shift=True, down=False))

        # Backspace passes through but the queue/model see it.
        self.assertFalse(self.press(8))
        self.assertFalse(self.press(8, down=False))
        self.assertEqual(self.hook.engine.text, "")
        # Tab is unmapped and passes through.
        self.assertFalse(self.press(9))
        self.assertFalse(self.press(9, down=False))

    def test_ctrl_or_alt_shortcuts_pass_through(self):
        self.hook.set_mode("unicode")
        self.drain()
        self.assertFalse(self.press(ord("J"), ctrl=True))
        self.assertFalse(self.press(ord("J"), alt=True))
        self.assertEqual(self.hook.engine.text, "")

    def test_classic_mode_typing(self):
        self.hook.set_mode("classic")
        self.drain()
        self.assertTrue(self.press(71))  # '&'
        self.assertTrue(self.press(70))  # 'v' -> Juk 'Av'
        self.assertEqual(self.hook.engine.text, "Av")

    def test_phonetic_mode_typing(self):
        self.hook.set_mode("phonetic")
        self.drain()
        for vk in (ord("A"), ord("M"), ord("I"), 32):
            self.assertTrue(self.press(vk))
            self.assertTrue(self.press(vk, down=False))
        self.assertEqual(self.hook.engine.text, "আমি ")

    def test_injected_events_are_ignored_by_default(self):
        self.hook.set_mode("unicode")
        self.drain()
        self.assertFalse(
            self.hook._handle_key_event(kbd(ord("J"), LLKHF_INJECTED, 0), WM_KEYDOWN)
        )
        self.assertEqual(self.hook.engine.text, "")
        self.hook._accept_injected = True
        self.assertFalse(
            self.hook._handle_key_event(
                kbd(ord("J"), LLKHF_INJECTED, INJECT_MARKER), WM_KEYDOWN
            )
        )
        self.assertEqual(self.hook.engine.text, "")
        self.assertTrue(
            self.hook._handle_key_event(kbd(ord("J"), LLKHF_INJECTED, 0), WM_KEYDOWN)
        )
        self.assertEqual(self.hook.engine.text, "ক")

    def test_alt_flag_from_hook_struct_counts_as_alt(self):
        with mock.patch.object(global_hook.user32, "GetAsyncKeyState", return_value=0):
            ctrl, alt, shift = GlobalDASKEYHook._modifier_state(kbd(0x4A, LLKHF_ALTDOWN))
            self.assertEqual((ctrl, alt, shift), (False, True, False))

    def test_actions_from_one_key_are_batched_into_one_sendinput_call(self):
        calls = []

        def fake_send(events):
            calls.append(list(events))
            return len(events)

        hook = GlobalDASKEYHook(layouts=self.layouts, start_mode="unicode", announce=False)
        with mock.patch.object(global_hook, "_send_inputs", side_effect=fake_send):
            hook._inject_actions(
                (
                    Action("text", text="ক"),
                    Action("backspace", count=2),
                    Action("text", text="ো"),
                )
            )
        self.assertEqual(len(calls), 1)
        # 2 events per character (ক, ো) + 2 Backspace pairs = 8.
        self.assertEqual(len(calls[0]), 8)
        self.assertEqual(calls[0][0].ki.wScan, ord("ক"))
        self.assertEqual(calls[0][0].ki.dwFlags, global_hook.KEYEVENTF_UNICODE)
        self.assertEqual(
            calls[0][1].ki.dwFlags,
            global_hook.KEYEVENTF_UNICODE | global_hook.KEYEVENTF_KEYUP,
        )

    def test_hook_installs_and_uninstalls(self):
        hook = GlobalDASKEYHook(layouts=self.layouts, start_mode="english", announce=False)
        hook.start()
        try:
            self.assertTrue(hook.is_running)
            self.assertIsNotNone(hook._hook_handle)
        finally:
            hook.stop()
        self.assertFalse(hook.is_running)
        self.assertIsNone(hook._hook_handle)


if __name__ == "__main__":
    unittest.main()
