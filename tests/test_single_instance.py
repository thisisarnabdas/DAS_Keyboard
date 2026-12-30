# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests for the single-instance application guard."""

from __future__ import annotations

import os
import sys
import unittest

from das_keyboard.single_instance import SingleInstanceGuard


class SingleInstanceTests(unittest.TestCase):
    def test_only_one_instance_can_hold_the_mutex(self):
        if sys.platform != "win32":
            self.skipTest("Windows named mutex test")
        name = f"Local\\DASKeyboard.Test.{os.getpid()}.{id(self)}"
        first = SingleInstanceGuard(name)
        second = SingleInstanceGuard(name)
        try:
            self.assertTrue(first.acquire())
            self.assertTrue(first.acquire())
            self.assertFalse(second.acquire())
            first.release()
            self.assertTrue(second.acquire())
            self.assertFalse(first.acquire())
            second.release()
            self.assertTrue(first.acquire())
        finally:
            first.release()
            second.release()


if __name__ == "__main__":
    unittest.main()
