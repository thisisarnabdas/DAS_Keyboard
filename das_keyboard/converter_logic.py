# SPDX-License-Identifier: AGPL-3.0-or-later
"""Converter adapters around the bundled converter 0.6.2 package."""

from __future__ import annotations

import os
import re
import threading

_LOCK = threading.RLock()


def parse_keep_words(text: str | None) -> list[str]:
    """Split a Keep English words field into individual words."""

    if not text:
        return []
    return [word for word in re.split(r"[\s,]+", str(text).strip()) if word]


def to_unicode(text: str, keep_words: str | list[str] | None = None) -> str:
    """Convert Classic ANSI text to Unicode."""

    from vendor.converter import convert_text

    words = (
        parse_keep_words(keep_words)
        if isinstance(keep_words, str) or keep_words is None
        else list(keep_words)
    )
    with _LOCK:
        return convert_text(text or "", keep_latin=words)


def convert_file_ui(
    src: str | os.PathLike[str],
    out_dir: str | os.PathLike[str],
    *,
    output_format: str | None = None,
    keep_words: str | list[str] | None = None,
) -> dict[str, str]:
    """Convert a PDF or DOCX file with the bundled converter.

    Returns ``{format: path}`` for each written output file.
    """

    from vendor.converter import convert_file

    words = (
        parse_keep_words(keep_words)
        if isinstance(keep_words, str) or keep_words is None
        else list(keep_words)
    )
    kwargs: dict[str, object] = {"keep_latin": words}
    if output_format:
        kwargs["formats"] = (output_format,)
    with _LOCK:
        return convert_file(str(src), str(out_dir), **kwargs)
