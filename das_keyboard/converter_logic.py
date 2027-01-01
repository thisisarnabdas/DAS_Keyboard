# SPDX-License-Identifier: AGPL-3.0-or-later
"""Converter adapters around the bundled ansi2unicode library."""

from __future__ import annotations

import os
import sys
import threading

from .paths import ansi2unicode_root

_LOCK = threading.RLock()
_LIBRARY = None


def _library():
    global _LIBRARY
    library = _LIBRARY
    if library is not None:
        return library
    if not getattr(sys, "frozen", False):
        root = ansi2unicode_root()
        if root.is_dir() and str(root) not in sys.path:
            sys.path.insert(0, str(root))
    import ansi2unicode

    _LIBRARY = ansi2unicode
    return ansi2unicode


def parse_keep_words(text: str | None) -> list[str]:
    """Split a Keep English words field into individual words."""

    if not text:
        return []
    words: list[str] = []
    for chunk in str(text).split():
        if "," in chunk:
            words.extend(part for part in chunk.split(",") if part)
        else:
            words.append(chunk)
    return words


def to_unicode(text: str, keep_words: str | list[str] | None = None) -> str:
    """Convert Classic ANSI text to Unicode."""

    words = (
        parse_keep_words(keep_words)
        if isinstance(keep_words, str) or keep_words is None
        else list(keep_words)
    )
    with _LOCK:
        return _library().convert_text(text or "", keep_latin=words)


def convert_file_ui(
    src: str | os.PathLike[str],
    out_dir: str | os.PathLike[str],
    *,
    output_format: str | None = None,
    keep_words: str | list[str] | None = None,
) -> dict[str, str]:
    """Convert a PDF or DOCX file with the bundled ansi2unicode library.

    Returns ``{format: path}`` for each written output file.
    """

    words = (
        parse_keep_words(keep_words)
        if isinstance(keep_words, str) or keep_words is None
        else list(keep_words)
    )
    kwargs: dict[str, object] = {"keep_latin": words}
    if output_format:
        kwargs["formats"] = (output_format,)
    with _LOCK:
        return _library().convert_file(str(src), str(out_dir), **kwargs)
