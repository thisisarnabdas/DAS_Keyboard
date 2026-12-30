# SPDX-License-Identifier: AGPL-3.0-or-later
"""DAS Keyboard entry point."""

from __future__ import annotations

import sys

from das_keyboard.main import main, run_self_test

__all__ = ["main", "run_self_test"]


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
