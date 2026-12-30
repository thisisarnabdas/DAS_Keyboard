# Copyright (C) 2026 Arnab Das
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Allow ``python -m converter``."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
